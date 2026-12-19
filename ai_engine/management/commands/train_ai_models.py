"""Train and evaluate baseline category and priority ML models."""

from django.core.management.base import BaseCommand
from ai_engine.classification.classifier import train_and_evaluate as train_categories
from ai_engine.priority.predictor import train_and_evaluate as train_priorities
from complaints.models import Complaint


class Command(BaseCommand):
    help = "Train TF-IDF + LogisticRegression baseline models and save evaluation metrics."

    def add_arguments(self, parser):
        parser.add_argument(
            "--include-db",
            action="store_true",
            help="Include staff-confirmed complaints from the database as extra training data.",
        )

    def handle(self, *args, **options):
        extra_cat = []
        extra_prio = []
        if options.get("include_db"):
            confirmed = Complaint.objects.filter(
                confirmed_category__isnull=False
            ).select_related("confirmed_category")
            for c in confirmed:
                text = f"{c.title}. {c.description}".strip()
                extra_cat.append((text, c.confirmed_category.name))
                extra_prio.append((text, c.confirmed_priority))

        cat_metrics = train_categories(extra_samples=extra_cat or None)
        prio_metrics = train_priorities(extra_samples=extra_prio or None)

        self.stdout.write(
            self.style.SUCCESS(
                f"Category model trained ({cat_metrics['total_samples']} samples) — "
                f"Accuracy: {cat_metrics['accuracy']:.2%}, Macro F1: {cat_metrics['macro_f1']:.2%}"
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Priority model trained ({prio_metrics['total_samples']} samples) — "
                f"Accuracy: {prio_metrics['accuracy']:.2%}"
            )
        )
