from django.core.management.base import BaseCommand
from app.tasks_pipeline import task_run_cycle

class Command(BaseCommand):
    help = "Runs the full ingestion pipeline for a forecast cycle."

    def add_arguments(self, parser):
        parser.add_argument("--model", required=True)
        parser.add_argument("--cycle", required=True)
        parser.add_argument("--url", required=True)

    def handle(self, *args, **options):
        result = task_run_cycle.delay(
            options["model"],
            options["cycle"],
            options["url"],
        )
        self.stdout.write(f"Pipeline started. Celery Task ID = {result.id}")
