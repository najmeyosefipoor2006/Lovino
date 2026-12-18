"""Module-owned data lifecycle. Never deletes catalog rows or another owner's records."""
from django.db.models import Max
from ai_chat.models import Conversation
from memory.models import AssistantMemory
from weddings.models import EconomyPlan, PlanningTask, SavedPackage, WeddingExpense, WeddingGuest

SCOPES = {"memory", "memory_field", "conversations", "packages", "tasks", "guests", "expenses", "economy", "all"}


def erase_owned_data(key, scope, field=None):
    if scope not in SCOPES:
        raise ValueError("Unknown deletion scope")
    if scope in {"memory", "all"}:
        AssistantMemory.objects.filter(owner_key=key).delete()
        for conversation in Conversation.objects.filter(owner_key=key):
            conversation.facts, conversation.pending_field = {}, ""
            conversation.context_start_sequence = conversation.messages.aggregate(last=Max("sequence"))["last"] or 0
            conversation.save(update_fields=["facts", "pending_field", "context_start_sequence"])
    if scope == "memory_field":
        memory = AssistantMemory.objects.filter(owner_key=key).first()
        if memory:
            memory.facts.pop(field, None)
            if field in {"priorities", "low_priorities", "excluded_categories", "require_parking", "require_open_space", "forbid_parking", "forbid_open_space"}:
                memory.facts.pop("package_brief", None)
            memory.save()
        for conversation in Conversation.objects.filter(owner_key=key):
            conversation.facts.pop(field, None)
            if field in {"priorities", "low_priorities", "excluded_categories", "require_parking", "require_open_space", "forbid_parking", "forbid_open_space"}:
                conversation.facts.pop("package_brief", None)
            conversation.pending_field = ""
            conversation.context_start_sequence = conversation.messages.aggregate(last=Max("sequence"))["last"] or 0
            conversation.save(update_fields=["facts", "pending_field", "context_start_sequence"])
    for name, model in (("conversations", Conversation), ("economy", EconomyPlan), ("expenses", WeddingExpense), ("guests", WeddingGuest), ("tasks", PlanningTask), ("packages", SavedPackage)):
        if scope in {name, "all"}:
            model.objects.filter(owner_key=key).delete()
    if scope == "packages":
        # Calculations can also contain catalog snapshots.
        EconomyPlan.objects.filter(owner_key=key).update(result={})
