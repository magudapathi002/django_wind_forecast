from django.core.management.base import BaseCommand
from app.tasks import download_grib_and_store
from django.conf import settings

class Command(BaseCommand):
    help = 'Ingest a model run cycle: download grib and spawn conversion/extraction.'

    def add_arguments(self, parser):
        parser.add_argument('--model', required=True)
        parser.add_argument('--cycle', required=True)
        parser.add_argument('--url', required=False)

    def handle(self, *args, **options):
        model = options['model']
        cycle = options['cycle']
        url = options.get('url')
        if not url:
            self.stdout.write(self.style.ERROR('No URL provided; please pass --url <grib_url>'))
            return
        self.stdout.write(f'Downloading {model} {cycle} from {url}...')
        res = download_grib_and_store.delay(model, cycle, url)
        self.stdout.write('Download task queued: task id = %s' % res.id)
