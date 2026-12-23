"""项目接口。"""
from django.db.models import Count, Q
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import User
from apps.common.pagination import StandardPagination
from apps.common.viewset import BaseModelViewSet
from apps.projects.models import Project, ProjectMember
from apps.projects.serializers import ProjectMemberSerializer, ProjectSerializer


class ProjectViewSet(BaseModelViewSet):
    queryset = Project.objects.select_related("owner")
    serializer_class = ProjectSerializer
    capability_namespace = "project"
    search_fields = ["name", "code", "description"]
    filterset_fields = ["status"]
    ordering_fields = ["created_at", "updated_at", "name"]

    def get_queryset(self):
        queryset = Project.objects.select_related("owner").annotate(
            api_count=Count("apis", distinct=True),
            case_count=Count("testcases", distinct=True),
            member_count=Count("members", distinct=True),
            environment_count=Count("environments", distinct=True),
        ).order_by("-updated_at")
        if self.action == "list":
            user = self.request.user
            if not user.is_platform_admin:
                queryset = queryset.filter(members__user=user)
        return queryset

    def perform_create(self, serializer):
        project = serializer.save(owner=self.request.user)
        ProjectMember.objects.create(
            project=project,
            user=self.request.user,
            role=ProjectMember.Role.OWNER,
        )
        self.log_action(
            action=f"创建{project._meta.verbose_name}",
            action_code="create",
            instance=project,
        )

    def assert_project_manage(self, project) -> None:
        """项目本体（含成员管理）仅平台管理员或项目负责人/维护者可操作。"""
        user = self.request.user
        if user.is_platform_admin:
            return
        member = (
            ProjectMember.objects.filter(project=project, user=user)
            .only("role")
            .first()
        )
        if member is None or member.role not in (
            ProjectMember.Role.OWNER,
            ProjectMember.Role.MAINTAINER,
        ):
            raise PermissionDenied("仅项目负责人或维护者可管理该项目")

    def perform_update(self, serializer):
        self.assert_project_manage(serializer.instance)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self.assert_project_manage(instance)
        super().perform_destroy(instance)

    def get_required_capability(self) -> str:
        if self.action == "members":
            return "project:read" if self.request.method in ("GET", "HEAD") else "project:write"
        return super().get_required_capability()

    @action(detail=True, methods=["get", "post"], url_path="members")
    def members(self, request, pk=None):
        project = self.get_object()
        if request.method == "GET":
            members = project.members.select_related("user").order_by("id")
            search = request.query_params.get("search")
            if search:
                members = members.filter(
                    Q(user__username__icontains=search) | Q(user__name__icontains=search)
                )
            paginator = StandardPagination()
            page = paginator.paginate_queryset(members, request, view=self)
            serializer = ProjectMemberSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        self.assert_project_manage(project)
        serializer = ProjectMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        member, created = ProjectMember.objects.update_or_create(
            project=project,
            user=user,
            defaults={"role": serializer.validated_data.get("role", ProjectMember.Role.MEMBER)},
        )
        self.log_action(
            action="添加项目成员",
            action_code="update",
            target_type="project_member",
            target_name=f"{project.name} - {user.display_name}",
            detail={"project_id": project.id, "user_id": user.id, "role": member.role},
        )
        return Response(
            ProjectMemberSerializer(member).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=True, methods=["delete"], url_path=r"members/(?P<user_id>\d+)")
    def remove_member(self, request, pk=None, user_id=None):
        project = self.get_object()
        self.assert_project_manage(project)
        if int(user_id) == project.owner_id:
            raise ValidationError("不能移除项目负责人")
        deleted, _ = ProjectMember.objects.filter(
            project=project, user_id=user_id
        ).delete()
        if not deleted:
            raise ValidationError("成员不存在")
        self.log_action(
            action="移除项目成员",
            action_code="delete",
            target_type="project_member",
            target_name=str(user_id),
            detail={"project_id": project.id, "user_id": int(user_id)},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get"], url_path="candidate-users")
    def candidate_users(self, request, pk=None):
        """可加入项目的用户列表（排除已加入成员）。"""
        project = self.get_object()
        existing = project.members.values_list("user_id", flat=True)
        users = User.objects.exclude(id__in=existing).filter(is_active=True)[:100]
        return Response(
            [
                {"id": user.id, "username": user.username, "display_name": user.display_name}
                for user in users
            ]
        )
