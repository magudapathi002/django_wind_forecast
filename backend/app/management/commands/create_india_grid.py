from django.core.management.base import BaseCommand
from app.models import Location
from django.contrib.gis.geos import Point

class Command(BaseCommand):
    help = "Create India grid points at 0.1 degree resolution."

    def handle(self, *args, **kwargs):
        lon_min, lon_max = 68, 98      # India bounding box
        lat_min, lat_max = 6, 37
        step = 0.1  # ~10–11 km grid

        locations = []
        count = 0

        for lat in self._frange(lat_min, lat_max, step):
            for lon in self._frange(lon_min, lon_max, step):
                locations.append(Location(
                    name=None,
                    lat=lat,
                    lon=lon,
                    geom=Point(lon, lat)
                ))
                count += 1

        Location.objects.bulk_create(locations, batch_size=5000)
        self.stdout.write(self.style.SUCCESS(f"Inserted {count} grid points."))

    def _frange(self, start, stop, step):
        while start <= stop:
            yield round(start, 4)
            start += step
