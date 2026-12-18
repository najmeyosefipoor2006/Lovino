from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods


def adopt_guest_history(request, user):
    from ai_chat.models import Conversation
    from memory.models import AssistantMemory
    guest_id = request.session.get("chat_guest_key")
    if not guest_id:
        return
    guest_key, user_key = "guest:" + guest_id, f"user:{user.pk}"
    with transaction.atomic():
        Conversation.objects.filter(owner_key=guest_key).update(owner_key=user_key)
        from weddings.models import EconomyPlan, PlanningTask, WeddingGuest, WeddingExpense, SavedPackage
        templates = list(PlanningTask.objects.filter(owner_key=user_key, template_key__isnull=False).values_list("template_key", flat=True))
        PlanningTask.objects.filter(owner_key=guest_key, template_key__in=templates).update(template_key=None)
        for model in (PlanningTask, WeddingGuest, WeddingExpense, SavedPackage):
            model.objects.filter(owner_key=guest_key).update(owner_key=user_key)
        if EconomyPlan.objects.filter(owner_key=user_key).exists():
            # Keep the signed-in plan; preserve the guest scenario as a package.
            guest_plan = EconomyPlan.objects.filter(owner_key=guest_key).first()
            if guest_plan and guest_plan.result.get("economic") and not guest_plan.saved_package_id:
                SavedPackage.objects.create(owner_key=user_key, title="برنامه اقتصادی پیش از ورود", snapshot=guest_plan.result["economic"])
            EconomyPlan.objects.filter(owner_key=guest_key).delete()
        else:
            EconomyPlan.objects.filter(owner_key=guest_key).update(owner_key=user_key)
        guest = AssistantMemory.objects.filter(owner_key=guest_key).first()
        if guest:
            memory, _ = AssistantMemory.objects.get_or_create(owner_key=user_key)
            memory.facts = {**guest.facts, **memory.facts}
            memory.save()
            guest.delete()


class WeddingLoginView(LoginView):
    template_name = "registration/login.html"

    def form_valid(self, form):
        adopt_guest_history(self.request, form.get_user())
        return super().form_valid(form)


@require_http_methods(["GET", "POST"])
def signup(request):
    if request.user.is_authenticated:
        return redirect("ai_chat:chat")
    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        adopt_guest_history(request, user)
        login(request, user)
        return redirect("ai_chat:chat")
    return render(request, "registration/signup.html", {"form": form})
