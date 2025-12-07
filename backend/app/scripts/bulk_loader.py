"""
Usage:
  python bulk_loader.py --zarr out.zarr --update-cycle 20251206_00 --vars u10,v10,temp --freq 15min --batch-size 50000

Notes:
 - Assumes your Django/Timescale table is named 'app_measurement' and columns:
   (location_id, variable_id, datetime, level, value, update_cycle_id)
 - Requires psycopg2, xarray, pandas, scipy
"""

import argparse
import os
import tempfile
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import xarray as xr
import psycopg2
from scipy.interpolate import PchipInterpolator

# DB connection via environment variables
DB_HOST = os.environ.get('DB_HOST', 'timescaledb')
DB_PORT = int(os.environ.get('DB_PORT', '5432'))
DB_NAME = os.environ.get('DB_NAME', 'wind')
DB_USER = os.environ.get('DB_USER', 'postgres')
DB_PASS = os.environ.get('DB_PASS', 'postgres')

def fetch_locations(conn, bbox=None):
    """
    Return list of dicts: [{'id':..., 'lat':..., 'lon':...}, ...]
    If bbox provided: (lon_min, lat_min, lon_max, lat_max)
    """
    cur = conn.cursor()
    if bbox:
        lon_min, lat_min, lon_max, lat_max = bbox
        sql = """
        SELECT id, ST_Y(geom::geometry) as lat, ST_X(geom::geometry) as lon
        FROM app_location
        WHERE geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326)
        """
        cur.execute(sql, (lon_min, lat_min, lon_max, lat_max))
    else:
        cur.execute("SELECT id, ST_Y(geom::geometry) as lat, ST_X(geom::geometry) as lon FROM app_location")
    rows = cur.fetchall()
    locs = [{'id': r[0], 'lat': float(r[1]), 'lon': float(r[2])} for r in rows]
    cur.close()
    return locs

def fetch_variable_map(conn, var_names):
    """
    Map variable name -> id from app_variable, create if missing.
    Returns dict name->id.
    """
    cur = conn.cursor()
    existing = {}
    cur.execute("SELECT id, name FROM app_variable WHERE name = ANY(%s)", (var_names,))
    for r in cur.fetchall():
        existing[r[1]] = r[0]
    result = {}
    for v in var_names:
        if v in existing:
            result[v] = existing[v]
        else:
            cur.execute("INSERT INTO app_variable (name) VALUES (%s) RETURNING id", (v,))
            vid = cur.fetchone()[0]
            conn.commit()
            result[v] = vid
    cur.close()
    return result

def datetime_to_epoch_seconds(dt):
    # dt: numpy.datetime64 or pandas.Timestamp
    if isinstance(dt, np.datetime64):
        return (pd.to_datetime(str(dt)).to_pydatetime() - datetime(1970,1,1, tzinfo=timezone.utc)).total_seconds()
    if isinstance(dt, pd.Timestamp):
        return (dt.to_pydatetime() - datetime(1970,1,1, tzinfo=timezone.utc)).total_seconds()
    raise ValueError("unsupported datetime type")

def do_temporal_pchip(orig_times, orig_values, target_times):
    """
    orig_times: 1D array of float seconds since epoch
    orig_values: 1D array values (NaNs allowed)
    target_times: 1D array of float seconds since epoch to interpolate
    Returns interpolated values (float)
    """
    # handle NaNs: PCHIP cannot accept NaNs. We'll mask NaNs and interpolate only where we have >=2 points.
    mask = ~np.isnan(orig_values)
    if mask.sum() == 0:
        return np.full_like(target_times, np.nan, dtype=float)
    if mask.sum() == 1:
        # constant fill
        return np.full_like(target_times, orig_values[mask][0], dtype=float)
    xi = orig_times[mask]
    yi = orig_values[mask]
    # PCHIP requires strictly increasing xi
    if np.any(np.diff(xi) <= 0):
        # fall back to linear unique sort
        uniq_idx = np.unique(xi, return_index=True)[1]
        xi = xi[uniq_idx]
        yi = yi[uniq_idx]
    pchip = PchipInterpolator(xi, yi, extrapolate=False)
    y = pchip(target_times)
    return y

def main(args):
    # open zarr
    ds = xr.open_zarr(args.zarr)
    # ensure time coordinate exists
    if 'time' not in ds.coords and 'valid_time' not in ds.coords:
        raise RuntimeError("No 'time' coord found in dataset; check your zarr.")
    time_coord_name = 'time' if 'time' in ds.coords else 'valid_time'
    times = pd.to_datetime(ds[time_coord_name].values)  # pandas DatetimeIndex
    times_seconds = np.array([ (t - pd.Timestamp("1970-01-01", tz='UTC')).total_seconds() for t in times ])

    # target timestamps
    start = times[0]
    end = times[-1]
    target_index = pd.date_range(start=start, end=end, freq=args.freq, tz='UTC')
    target_seconds = np.array([ (t - pd.Timestamp("1970-01-01", tz='UTC')).total_seconds() for t in target_index ])

    # Connect to DB
    conn = psycopg2.connect(host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASS)
    locs = fetch_locations(conn, bbox=args.bbox)
    if len(locs) == 0:
        print("No locations found for the provided bounding box.")
        return

    varnames = args.vars.split(',')
    var_map = fetch_variable_map(conn, varnames)

    # We'll accumulate rows into a temp CSV and then COPY
    tmp_csv = tempfile.NamedTemporaryFile(delete=False, mode='w', suffix='.csv')
    csv_path = tmp_csv.name
    tmp_csv.write("location_id,variable_id,datetime,level,value,update_cycle_id\n")
    tmp_csv.flush()

    # For each variable, interpolate spatially for all locations in one pass using xarray interp
    for var in varnames:
        if var not in ds.variables and var not in ds.data_vars:
            print(f"Variable {var} not present in dataset; skipping.")
            continue
        # xarray expects exact coordinate names; try latitude/longitude variants:
        # we'll call .interp(longitude=..., latitude=...) and hope dataset coord names match.
        # To be robust: use ds[var].interp(dict(lon=..., lat=...))
        da = ds[var]  # DataArray: dims (time, lat, lon) or similar
        # Ensure dims order: (time, lat, lon)
        # Use xarray's interp to compute spatial interpolation for each location
        lons = [loc['lon'] for loc in locs]
        lats = [loc['lat'] for loc in locs]
        try:
            # Build target coords as vectors
            interp_da = da.interp(longitude=xr.DataArray(lons, dims='points'), latitude=xr.DataArray(lats, dims='points'), method='linear')
            # interp_da dims: time x points
            # convert to numpy: shape (time, n_points)
            vals = interp_da.values  # ndarray (time, points) or (points, time)
            # Ensure shape (time, n_points)
            if vals.ndim == 2 and interp_da.dims[0] == 'points':
                vals = vals.T
        except Exception as e:
            print("xarray spatial interp failed:", e)
            # fallback: nearest neighbor using sel with method='nearest'
            try:
                interp_da = da.sel(longitude=xr.DataArray(lons, dims='points'), latitude=xr.DataArray(lats, dims='points'), method='nearest')
                vals = interp_da.values
                if vals.ndim == 2 and interp_da.dims[0] == 'points':
                    vals = vals.T
            except Exception as e2:
                print("fallback nearest failed:", e2)
                continue

        # For each location (column), do temporal interpolation to target_times using PCHIP
        n_points = len(locs)
        for idx_point in range(n_points):
            orig_vals = vals[:, idx_point].astype(float)  # may contain nan
            # convert to float64 and process NaNs
            interp_vals = do_temporal_pchip(times_seconds, orig_vals, target_seconds)
            # write rows for this location and variable
            location_id = locs[idx_point]['id']
            variable_id = var_map[var]
            level_val = None
            for t_idx, tstamp in enumerate(target_index):
                v = interp_vals[t_idx]
                if np.isnan(v):
                    continue  # skip missing
                # format datetime in ISO with timezone
                dt_iso = tstamp.isoformat()
                # CSV row
                tmp_csv.write(f"{location_id},{variable_id},{dt_iso},{'' if level_val is None else level_val},{v},{args.update_cycle}\n")
    tmp_csv.close()
    print("Wrote CSV:", csv_path)

    # Bulk load using COPY
    cur = conn.cursor()
    with open(csv_path, 'r') as f:
        # Skip header handled by COPY with HEADER
        sql = "COPY app_measurement (location_id, variable_id, datetime, level, value, update_cycle_id) FROM STDIN WITH (FORMAT csv, HEADER true)"
        cur.copy_expert(sql, f)
    conn.commit()
    cur.close()
    conn.close()
    print("Bulk copy complete. Removing CSV.")
    os.remove(csv_path)
    print("Done.")
