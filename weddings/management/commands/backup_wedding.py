"""Consistent SQLite backups, including when the application is running."""
import sqlite3
import uuid
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.utils import timezone


class Command(BaseCommand):
    help = "Create a consistent SQLite backup inside the project's backups directory."

    def handle(self, *args, **options):
        if connection.vendor != 'sqlite':
            raise CommandError('Use your database provider backup tooling for non-SQLite databases.')
        root = Path(settings.BASE_DIR).resolve()
        folder = (root / 'backups').resolve()
        if not folder.is_relative_to(root):
            raise CommandError('The backups folder must resolve inside the project.')
        folder.mkdir(exist_ok=True)
        target = folder / f"wedding_{timezone.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.sqlite3"
        connection.ensure_connection()
        with sqlite3.connect(target) as destination:
            connection.connection.backup(destination)
        self.stdout.write(self.style.SUCCESS(f'Backup created: {target}'))
