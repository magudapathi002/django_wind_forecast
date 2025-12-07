from django.contrib import admin
from .models import UpdateCycle, Location, Variable, Measurement

@admin.register(UpdateCycle)
class UpdateCycleAdmin(admin.ModelAdmin):
    list_display = ('id', 'model_name', 'run_time', 'created_at')
    search_fields = ('id', 'model_name')

@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'lat', 'lon')
    search_fields = ('name',)
    list_filter = ()

@admin.register(Variable)
class VariableAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'unit')
    search_fields = ('name',)

@admin.register(Measurement)
class MeasurementAdmin(admin.ModelAdmin):
    list_display = ('id', 'location', 'variable', 'datetime', 'value', 'update_cycle')
    list_filter = ('variable', 'update_cycle')
    search_fields = ('location__name',)
    date_hierarchy = 'datetime'
