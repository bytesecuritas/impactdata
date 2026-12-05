from django.core.management.base import BaseCommand, CommandError

from audit.services import verify_chain


class Command(BaseCommand):
    help = "Vérifie l'intégrité de la chaîne de hash du journal d'audit (R22)."

    def handle(self, *args, **options):
        report = verify_chain()
        if not report.ok:
            raise CommandError(
                f'Chaîne rompue à l’entrée #{report.first_broken_id} ({report.reason}) '
                f'après {report.checked} entrées vérifiées.'
            )
        self.stdout.write(self.style.SUCCESS(f'Chaîne intègre : {report.checked} entrées vérifiées.'))
