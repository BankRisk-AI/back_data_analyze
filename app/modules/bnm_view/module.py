from app.core.module import ModuleSpec
from app.modules.bnm_view.presentation.router import build_router

SPEC = ModuleSpec(
    name="bnm_view",
    description="Read-only API of the Moldovan banks (BNM DRSB1): the recorded H4 run and the eba_bnm panel. Never writes.",
    router_factory=build_router,
    migrations_dir=None,
    tags=[{"name": "bnm", "description": "Moldovan banks (BNM DRSB1): status per quarter, series and the rules behind a status. "
                                          "Read-only, from BNM_DATABASE_URL and the recorded H4 run."}],
)
