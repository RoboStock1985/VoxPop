# Errata: helpers-nokill
- §3.3 "waits 10 s" / "its work item fails with that reason": decided that a helper which ends within
  the grace period after SIGTERM still fails its call (HelperTimeout / HelperCancelled); only a
  helper still running becomes HelperAbandoned. All derive from HelperError.
- §3.3 sampler overlap: the SamplerGuard stays busy until the abandoned process really exits, so
  samples are `not_measurable` (NotMeasurable) for as long as the earlier call runs.
- §3.4 identity marks for interop tools: interop.py has no Paths, so it inherits the engine's
  environment unless the engine calls interop.set_tool_env(helpers.tool_environment(paths)).
