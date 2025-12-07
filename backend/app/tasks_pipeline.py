import os
import subprocess
import tempfile
from datetime import datetime

import numpy as np
import pandas as pd
import xarray as xr
from scipy.interpolate import PchipInterpolator
from celery import shared_task
from django.conf import settings
from minio import Minio
import psycopg2

from app.models import UpdateCycle, Variable, Location


def get_db_conn():
    return psycopg2.connect(
        host=settings.DATABASES['default']['HOST'],
        port=settings.DATABASES['default']['PORT'],
        dbname=settings.DATABASES['default']['NAME'],
        user=settings.DATABASES['default']['USER'],
        password=settings.DATABASES['default']['PASSWORD'],
    )

# -------------------------------------------------------------------
# TASK 1: DOWNLOAD GRIB + STORE IN MINIO
# -------------------------------------------------------------------

@shared_task
def task_download_grib(model_name, cycle, url):
    local_path = f"/tmp/{model_name}_{cycle}.grb"

    # Download
    cmd = ["curl", "-s", "-L", "-o", local_path, url]
    subprocess.check_call(cmd)

    # Upload to MinIO
    client = Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=False,
    )

    bucket = settings.MINIO_BUCKET
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)

    object_name = f"{model_name}/{cycle}/{model_name}_{cycle}.grb"
    client.fput_object(bucket, object_name, local_path)

    os.remove(local_path)
    return object_name


# -------------------------------------------------------------------
# TASK 2: CONVERT GRIB → ZARR
# -------------------------------------------------------------------

@shared_task
def task_convert_to_zarr(model_name, cycle, object_name):
    """ GRIB downloaded → convert locally → upload Zarr to MinIO """
    client = Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=False,
    )
    tmp_grib = f"/tmp/{model_name}_{cycle}.grb"
    client.fget_object(settings.MINIO_BUCKET, object_name, tmp_grib)

    tmp_zarr = f"/tmp/{model_name}_{cycle}.zarr"

    # Convert using xarray + cfgrib
    ds = xr.open_dataset(tmp_grib, engine="cfgrib")

    # India bounding box
    lon_name = "longitude" if "longitude" in ds.coords else "lon"
    lat_name = "latitude" if "latitude" in ds.coords else "lat"

    ds = ds.sel({lon_name: slice(68, 98), lat_name: slice(37, 6)})

    ds.to_zarr(tmp_zarr, mode="w")

    # Upload the Zarr directory as a tarball
    tar_path = tmp_zarr + ".tar"
    subprocess.check_call(["tar", "-cf", tar_path, "-C", "/tmp", f"{model_name}_{cycle}.zarr"])

    zarr_object = f"{model_name}/{cycle}/{model_name}_{cycle}.zarr.tar"
    client.fput_object(settings.MINIO_BUCKET, zarr_object, tar_path)

    os.remove(tmp_grib)
    os.remove(tar_path)

    return zarr_object


# -------------------------------------------------------------------
# TASK 3: EXTRACT + INTERPOLATE
# -------------------------------------------------------------------

def pchip_interpolate(times, values, target_times):
    mask = ~np.isnan(values)
    if mask.sum() < 2:
        return np.full_like(target_times, np.nan)
    model = PchipInterpolator(times[mask], values[mask], extrapolate=False)
    return model(target_times)

@shared_task
def task_extract_interpolate(model_name, cycle, zarr_object):
    client = Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=False,
    )

    # Download Zarr tar
    tar_path = f"/tmp/{model_name}_{cycle}.zarr.tar"
    client.fget_object(settings.MINIO_BUCKET, zarr_object, tar_path)

    # Extract tar
    extract_dir = f"/tmp/{model_name}_{cycle}.zarr"
    os.makedirs(extract_dir, exist_ok=True)
    subprocess.check_call(["tar", "-xf", tar_path, "-C", "/tmp"])

    ds = xr.open_zarr(extract_dir)

    time_var = "time" if "time" in ds.coords else "valid_time"
    times = pd.to_datetime(ds[time_var].values)
    times_sec = np.array([(t - pd.Timestamp("1970-01-01", tz="UTC")).total_seconds() for t in times])

    # 15-min interpolation
    target_index = pd.date_range(start=times[0], end=times[-1], freq="15min", tz="UTC")
    target_sec = np.array([(t - pd.Timestamp("1970-01-01", tz="UTC")).total_seconds() for t in target_index])

    # Get all locations from DB
    locations = list(Location.objects.all())

    # Variables from dataset
    dataset_vars = [v for v in ds.variables if ds[v].ndim >= 2]

    rows = []

    for var in dataset_vars:
        if var not in Variable.objects.values_list("name", flat=True):
            Variable.objects.create(name=var)

        variable_id = Variable.objects.get(name=var).id
        da = ds[var]

        for loc in locations:
            try:
                val_series = da.interp(
                    longitude=loc.lon,
                    latitude=loc.lat,
                    method="linear",
                ).values
            except Exception:
                continue

            val_interp = pchip_interpolate(times_sec, val_series, target_sec)

            for t, val in zip(target_index, val_interp):
                if not np.isnan(val):
                    rows.append((
                        loc.id,
                        variable_id,
                        t,
                        None,
                        float(val),
                        cycle,
                    ))

    return rows


# -------------------------------------------------------------------
# TASK 4: BULK INSERT
# -------------------------------------------------------------------

@shared_task
def task_bulk_insert(rows):
    conn = get_db_conn()
    cur = conn.cursor()

    sql = """
    INSERT INTO app_measurement
    (location_id, variable_id, datetime, level, value, update_cycle_id)
    VALUES (%s, %s, %s, %s, %s, %s)
    """

    cur.executemany(sql, rows)
    conn.commit()
    cur.close()
    conn.close()

    return len(rows)


# -------------------------------------------------------------------
# MASTER ORCHESTRATOR TASK
# -------------------------------------------------------------------

@shared_task
def task_run_cycle(model_name, cycle, url):
    """
    Runs:
    1) download GRIB
    2) convert → Zarr
    3) extract + interpolate
    4) bulk insert into DB
    """

    # Ensure UpdateCycle exists
    UpdateCycle.objects.update_or_create(
        id=cycle,
        defaults={
            "model_name": model_name,
            "run_time": datetime.utcnow()
        }
    )

    # Step 1
    object_name = task_download_grib(model_name, cycle, url)

    # Step 2
    zarr_object = task_convert_to_zarr(model_name, cycle, object_name)

    # Step 3
    rows = task_extract_interpolate(model_name, cycle, zarr_object)

    # Step 4
    inserted = task_bulk_insert(rows)

    return {
        "cycle": cycle,
        "inserted_rows": inserted,
    }
