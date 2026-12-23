"""环境变更时失效 Redis 缓存。"""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.environments.models import Environment, EnvironmentVariable
from apps.environments.services import invalidate_environment_cache


@receiver([post_save, post_delete], sender=Environment)
def _invalidate_environment(sender, instance, **kwargs):
    invalidate_environment_cache(instance.id)


@receiver([post_save, post_delete], sender=EnvironmentVariable)
def _invalidate_environment_variable(sender, instance, **kwargs):
    invalidate_environment_cache(instance.environment_id)
