from canuseeme_core.actions.catalog import ActionCatalog
from canuseeme_core.actions.types import ActionRequest
from canuseeme_core.config import Config
from canuseeme_core.plugins import load_object
from canuseeme_core.safety.obstacles import ObstacleChecker
from canuseeme_core.safety.policies import BUILTIN_POLICIES, CatalogPolicy, Policy, SafetyContext, Verdict


class SafetyPipeline:
    """Runs policies in order; the first denial wins."""

    def __init__(self, policies: list[Policy]):
        self.policies = policies

    @classmethod
    def from_config(cls, config: Config, catalog: ActionCatalog, obstacles: ObstacleChecker) -> "SafetyPipeline":
        names = list(config.safety.policies)
        if "catalog" in names:
            names.remove("catalog")
        policies: list[Policy] = [CatalogPolicy(config, catalog, obstacles)]  # always first: others rely on it
        for name in names:
            policy_cls = BUILTIN_POLICIES.get(name) or load_object(name)
            policies.append(policy_cls(config, catalog, obstacles))
        return cls(policies)

    def evaluate(self, request: ActionRequest, ctx: SafetyContext) -> Verdict:
        current = request
        for policy in self.policies:
            verdict = policy.check(current, ctx)
            if not verdict.allowed:
                return verdict
            current = verdict.request
        for policy in self.policies:
            policy.accepted(current, ctx)
        return Verdict(True, current)
