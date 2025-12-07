from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        # ('app', '0002_hypertable'),
    ]

    operations = [
        migrations.AddIndex(
            model_name='measurement',
            index=models.Index(
                fields=['datetime', 'location', 'variable'],
                name='idx_dt_loc_var'
            ),
        ),
        migrations.AddIndex(
            model_name='measurement',
            index=models.Index(
                fields=['datetime', 'variable'],
                name='idx_dt_var'
            ),
        ),
    ]
