from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from . import models as m
from .access import HEAD, role_of


class LearningOutcomeInline(admin.TabularInline):
    model = m.LearningOutcome
    extra = 0


class AssessmentInline(admin.TabularInline):
    model = m.Assessment
    extra = 0
    autocomplete_fields = ("replaces",)


class EnrollmentInline(admin.TabularInline):
    model = m.Enrollment
    extra = 0
    autocomplete_fields = ("student",)


class AssessmentLOWeightInline(admin.TabularInline):
    model = m.AssessmentLOWeight
    extra = 0


class LOPOWeightInline(admin.TabularInline):
    model = m.LOPOWeight
    extra = 0


@admin.register(m.Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ("year", "season")
    list_filter = ("season",)

class POComponentInline(admin.TabularInline):
    model = m.POComponent
    extra = 0


@admin.register(m.POComponent)
class POComponentAdmin(admin.ModelAdmin):
    list_display = ("program_outcome", "code", "description")
    list_filter = ("program_outcome",)
    search_fields = (
        "program_outcome__code",
        "code",
        "description",
    )
    list_select_related = ("program_outcome",)

@admin.register(m.ProgramOutcome)
class ProgramOutcomeAdmin(admin.ModelAdmin):
    list_display = ("code", "description")
    search_fields = ("code", "description")
    inlines = (POComponentInline,)


@admin.register(m.Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "ects", "is_elective", "threshold")
    list_filter = ("is_elective",)
    search_fields = ("code", "name")

@admin.register(m.CourseOffering)
class CourseOfferingAdmin(admin.ModelAdmin):
    list_display = ("course", "term", "ects")
    list_filter = ("term",)
    list_select_related = ("course", "term")
    search_fields = ("course__code", "course__name")
    autocomplete_fields = ("course",)
    filter_horizontal = ("instructors",)
    inlines = (LearningOutcomeInline, AssessmentInline, EnrollmentInline)

    def get_readonly_fields(self, request, obj=None):
        readonly_fields = super().get_readonly_fields(request, obj)
        if obj is None or role_of(request.user) != HEAD:
            return (*readonly_fields, "ects")
        return readonly_fields


@admin.register(m.LearningOutcome)
class LearningOutcomeAdmin(admin.ModelAdmin):
    list_display = ("code", "offering", "description")
    list_filter = ("offering__term",)
    list_select_related = ("offering__course", "offering__term")
    search_fields = ("code", "offering__course__code")
    autocomplete_fields = ("offering",)
    inlines = (LOPOWeightInline,)


@admin.register(m.Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = ("name", "offering", "max_score")
    list_filter = ("offering__term",)
    list_select_related = ("offering__course", "offering__term")
    search_fields = ("name", "offering__course__code")
    autocomplete_fields = ("offering", "replaces")
    inlines = (AssessmentLOWeightInline,)


@admin.register(m.Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("student", "offering")
    list_filter = ("offering__term",)
    list_select_related = ("student", "offering__course", "offering__term")
    search_fields = ("student__username", "offering__course__code")
    autocomplete_fields = ("offering", "student")


@admin.register(m.Grade)
class GradeAdmin(admin.ModelAdmin):
    list_display = ("enrollment", "assessment", "status", "score")
    list_filter = ("status", "assessment__offering__term")
    list_select_related = (
        "enrollment__student",
        "enrollment__offering__course",
        "assessment__offering__course",
    )
    autocomplete_fields = ("enrollment", "assessment")
    readonly_fields = ("term",)


@admin.register(m.GradeChange)
class GradeChangeAdmin(admin.ModelAdmin):
    list_display = ("changed_at", "grade_id", "action", "score_change", "changed_by")
    list_filter = ("action", "changed_at")
    search_fields = ("grade_id__exact", "changed_by")
    readonly_fields = ("changed_at", "grade_id", "action", "changed_by", "before", "after")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description=_("Score"))
    def score_change(self, obj):
        def score(row):
            if not row:
                return "none"
            return "absent" if row.get("status") == "absent" else row.get("score")

        if obj.action == m.GradeChange.Action.CREATED:
            return score(obj.after)
        if obj.action == m.GradeChange.Action.DELETED:
            return score(obj.before)
        return f"{score(obj.before)} → {score(obj.after)}"


@admin.register(m.AssessmentLOWeight)
class AssessmentLOWeightAdmin(admin.ModelAdmin):
    list_display = ("assessment", "learning_outcome", "weight")
    list_select_related = ("assessment", "learning_outcome")


@admin.register(m.LOPOWeight)
class LOPOWeightAdmin(admin.ModelAdmin):
    list_display = ("learning_outcome", "component", "weight")
    list_select_related = (
        "learning_outcome",
        "component__program_outcome",
    )



@admin.register(m.POAction)
class POActionAdmin(admin.ModelAdmin):
    list_display = ("program_outcome", "text", "score_then", "updated_by", "updated_at")
    readonly_fields = ("updated_at",)


@admin.register(m.PlanItem)
class PlanItemAdmin(admin.ModelAdmin):
    list_display = ("date", "offering", "kind", "week", "title")
    list_filter = ("kind", "offering__course")
    search_fields = ("title", "title_tr", "offering__course__code")
    list_select_related = ("offering__course", "offering__term")


@admin.register(m.CourseFile)
class CourseFileAdmin(admin.ModelAdmin):
    list_display = ("name", "offering", "kind", "size", "created_at")
    list_filter = ("kind", "offering__course")
    list_select_related = ("offering__course", "offering__term")
    fields = ("offering", "kind", "name")

    def has_add_permission(self, request):
        return False  # files come from the calendar page, which checks them

    def get_queryset(self, request):
        return super().get_queryset(request).defer("data")
