"""Example: a custom safety policy.

Enable it by adding its import path to safety.policies in your config:

    safety:
      policies: [catalog, command_intent, target_grounding, target_mention, obstacle, rate_limit,
                 "examples.custom_policy:QuietHoursPolicy"]
      options:
        quiet_hours: [22, 8]

(run from the repo root so `examples` is importable, or move it into your own package)
"""

from datetime import datetime

from canuseeme_core.actions.types import SOURCE_USER
from canuseeme_core.safety.policies import Policy, SafetyContext, Verdict


class QuietHoursPolicy(Policy):
    """No walking at night; gestures are still allowed."""

    def check(self, request, ctx: SafetyContext) -> Verdict:
        start, end = self.config.safety.options.get("quiet_hours", [22, 8])
        hour = datetime.fromtimestamp(ctx.now).hour
        is_quiet = hour >= start or hour < end
        if is_quiet and request.source == SOURCE_USER and self.spec(request).moves:
            return self.deny(request, "quiet_hours", "it is too late to walk around")
        return self.ok(request)
