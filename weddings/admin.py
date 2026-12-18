from django.contrib import admin
from .models import EconomyPlan, PlanningTask, SavedPackage, WeddingExpense, WeddingGuest, WeddingProfile, WeddingBudget

class PlanningAdmin(admin.ModelAdmin):
    list_display = ["__str__", "owner_key", "updated_at"]
    search_fields = ["owner_key"]
    readonly_fields = ["id", "created_at", "updated_at"]

@admin.register(PlanningTask)
class TaskAdmin(PlanningAdmin):
    list_filter = ["status", "category"]
    search_fields = ["title", "owner_key", "assignee"]

@admin.register(WeddingGuest)
class GuestAdmin(PlanningAdmin):
    list_filter = ["rsvp"]
    search_fields = ["name", "group", "owner_key"]

@admin.register(WeddingExpense)
class ExpenseAdmin(PlanningAdmin):
    list_filter = ["category"]
    search_fields = ["title", "vendor", "owner_key"]

@admin.register(SavedPackage)
class PackageAdmin(PlanningAdmin):
    list_filter = ["preferred"]
    readonly_fields = PlanningAdmin.readonly_fields + ["snapshot", "source_message", "parent", "version"]

admin.site.register(WeddingProfile)
admin.site.register(WeddingBudget)
@admin.register(EconomyPlan)
class EconomyAdmin(admin.ModelAdmin):
    list_display = ["owner_key", "updated_at"]
    search_fields = ["owner_key"]
    readonly_fields = ["owner_key", "preferences", "result", "saved_package", "updated_at"]

    def has_add_permission(self, request):
        return False
