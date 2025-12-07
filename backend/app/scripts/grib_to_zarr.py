"""
Usage:
  python grib_to_zarr.py input.grb out.zarr

This script reads a GRIB file (cfgrib backend) and writes a Zarr subset for India bbox.
"""
import xarray as xr
import sys

if len(sys.argv) < 3:
    print("Usage: python grib_to_zarr.py input.grb out.zarr")
    sys.exit(1)

input_file = sys.argv[1]
out_zarr = sys.argv[2]

# open with cfgrib engine (needs eccodes)
ds = xr.open_dataset(input_file, engine='cfgrib')

# India approx bbox: lon 68..98, lat 6..37
# cfgrib names may be 'longitude'/'latitude' or 'lon'/'lat'; try both
lon_names = [n for n in ds.coords if 'lon' in n.lower() or 'longitude' in n.lower()]
lat_names = [n for n in ds.coords if 'lat' in n.lower() or 'latitude' in n.lower()]
if lon_names and lat_names:
    lon_name = lon_names[0]
    lat_name = lat_names[0]
    ds = ds.sel({lon_name: slice(68, 98), lat_name: slice(37, 6)})
else:
    print("Couldn't find lon/lat coords in dataset. Writing full dataset.")
ds.to_zarr(out_zarr, mode='w')
print("Wrote:", out_zarr)
