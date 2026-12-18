from django.core.exceptions import ImproperlyConfigured
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from catalog.forms import WeddingNeedsForm

from .budget_advisor import build_budget_advice
from .dialogue import empty_state, process_message
from .forms import WeddingAssistantForm


SESSION_KEY = "assistant_state"
MAX_MESSAGE_LENGTH = 2000


def _get_cities(planner_form):
    return [
        str(value)
        for value, label in planner_form.fields["city"].choices
        if value not in ("", None)
    ]


def _get_state(request):
    """وضعیت مکالمه فقط از Session خوانده می‌شود."""
    state = request.session.get(SESSION_KEY)

    if (
        not isinstance(state, dict)
        or not isinstance(state.get("needs"), dict)
        or not isinstance(state.get("history"), list)
        or not isinstance(state.get("pending_field"), (str, type(None)))
    ):
        request.session.pop(SESSION_KEY, None)
        return empty_state()

    return state


@require_http_methods(["GET", "POST"])
def wedding_assistant(request):
    if (
        request.method == "POST"
        and request.POST.get("action") == "reset"
    ):
        request.session.pop(SESSION_KEY, None)
        return redirect(request.path)

    planner_form = WeddingNeedsForm()

    for field in ("city", "guest_count", "total_budget"):
        if field not in planner_form.fields:
            raise ImproperlyConfigured(
                f"فرم برنامه‌ریز باید فیلد {field} داشته باشد."
            )

    cities = _get_cities(planner_form)
    state = _get_state(request)

    form = WeddingAssistantForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and form.is_valid():
        message = form.cleaned_data["message"].strip()

        if not message:
            form.add_error("message", "لطفاً پیام خود را وارد کنید.")

        elif len(message) > MAX_MESSAGE_LENGTH:
            form.add_error(
                "message",
                "هر پیام حداکثر می‌تواند ۲۰۰۰ نویسه داشته باشد.",
            )

        else:
            state = process_message(state, message, cities)
            request.session[SESSION_KEY] = state
            return redirect(request.path)

    needs = state["needs"]

    planner_form.initial.update({
        field: value
        for field, value in needs.items()
        if field in planner_form.fields
    })

    required = ("city", "guest_count", "total_budget")
    ready_for_search = all(field in needs for field in required)

    return render(
        request,
        "assistant/wedding_assistant.html",
        {
            "form": form,
            "state_error": None,
            "conversation_history": state["history"],
            "saved_style": needs.get("style"),
            "planner_form": planner_form if ready_for_search else None,
            "budget_advice": build_budget_advice(needs),
        },
    )