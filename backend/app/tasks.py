from celery import shared_task
from django.conf import settings
import subprocess
import os
from minio import Minio

@shared_task(bind=True)
def download_grib_and_store(self, model_name, cycle, url):
    """
    Download GRIB2 from url and upload to MinIO bucket.
    Returns object name on success.
    """
    local_path = f"/tmp/{model_name}_{cycle}.grb"
    try:
        cmd = ["curl", "-s", "-L", "-o", local_path, url]
        subprocess.check_call(cmd)

        client = Minio(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=False
        )
        bucket = settings.MINIO_BUCKET
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)

        object_name = f"{model_name}/{cycle}/{os.path.basename(local_path)}"
        client.fput_object(bucket, object_name, local_path)
        return {"bucket": bucket, "object": object_name}
    finally:
        if os.path.exists(local_path):
            os.remove(local_path)
