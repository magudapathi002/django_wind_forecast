from django.contrib.gis.db import models

class UpdateCycle(models.Model):
    id = models.CharField(max_length=32, primary_key=True)
    model_name = models.CharField(max_length=32)
    run_time = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

class Location(models.Model):
    name = models.CharField(max_length=128, blank=True, null=True)
    lon = models.FloatField()
    lat = models.FloatField()
    geom = models.PointField(srid=4326)

class Variable(models.Model):
    name = models.CharField(max_length=64, unique=True)
    unit = models.CharField(max_length=16, blank=True, null=True)

class Measurement(models.Model):
    location = models.ForeignKey(Location, on_delete=models.CASCADE)
    variable = models.ForeignKey(Variable, on_delete=models.CASCADE)
    datetime = models.DateTimeField(db_index=True)
    level = models.IntegerField(null=True, blank=True)
    value = models.FloatField()
    update_cycle = models.ForeignKey(UpdateCycle, on_delete=models.PROTECT)

    # class Meta:
        
    #     indexes = []
