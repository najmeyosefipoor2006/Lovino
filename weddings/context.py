"""Owner-scoped facts the consultant may use; exclude private contact fields."""
import re
from .models import PlanningTask, WeddingExpense, WeddingGuest


def planning_context(key):
    tasks = PlanningTask.objects.filter(owner_key=key)
    guests = WeddingGuest.objects.filter(owner_key=key)
    expenses = list(WeddingExpense.objects.filter(owner_key=key).values("title", "amount", "paid"))
    return {"tasks_total": tasks.count(), "tasks_done": tasks.filter(status="done").count(),
            "next_tasks": list(tasks.exclude(status="done").order_by("due_date", "created_at").values("title", "assignee")[:8]),
            "guests_confirmed": sum(guests.filter(rsvp="yes").values_list("party_size", flat=True)),
            "guests_pending": sum(guests.filter(rsvp="pending").values_list("party_size", flat=True)),
            "expense_total": sum(row["amount"] for row in expenses), "paid": sum(row["paid"] for row in expenses),
            "expense_count": len(expenses)}


def answer_planning_question(text, data):
    if re.search(r"(?:کارهای من|کارام|کارهای باقی مانده|کارهای مراسمم|چند تا کار.*(?:مونده|مانده)|چقدر.*کار.*انجام دادم)", text):
        lines = [f"از {data['tasks_total']} کار ثبت‌شده، {data['tasks_done']} کار انجام شده."]
        lines += ["• " + row["title"] + (" — مسئول: " + row["assignee"] if row["assignee"] else "") for row in data["next_tasks"]]
        lines.append("فهرست و مهلت‌ها رو در «برنامه و پیگیری مراسم» ببین و ویرایش کن.")
        return "\n".join(lines)
    if re.search(r"چقدر پرداخت کردم|چقدر بیعانه دادم|چقدر.*بدهکارم|مانده پرداخت من|هزینه های ثبت شده|هزینه هام چقدر", text):
        return f"بر اساس {data['expense_count']} هزینه‌ای که در برنامه ثبت کردی:\nهزینه کل: {data['expense_total']:,} تومان\nپرداخت‌شده: {data['paid']:,} تومان\nمانده پرداخت: {data['expense_total'] - data['paid']:,} تومان\nاین‌ها فقط مبالغ ثبت‌شده خودت هستند؛ هزینه‌های ثبت‌نشده در جمع نیستند."
    if re.search(r"چند.*(?:مهمان|مهمون).*(?:تایید|تأیید|جواب|پاسخ)|مهمونام.*(?:جواب|تایید)|وضعیت دعوت", text):
        return f"در فهرست مهمان‌ها {data['guests_confirmed']} نفر حضورشان را تأیید کرده‌اند و {data['guests_pending']} نفر منتظر پاسخ‌اند. برای پیگیری دعوت‌ها و چیدمان میزها بخش مهمان‌ها را باز کن."
    return None
