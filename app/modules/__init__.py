"""Registry of the application's modules. Adding a module = adding its SPEC here."""
from app.modules.auth.module import SPEC as AUTH
from app.modules.bnm_view.module import SPEC as BNM_VIEW
from app.modules.eba_ingest.module import SPEC as EBA_INGEST
from app.modules.eba_ml.module import SPEC as EBA_ML
from app.modules.eba_processing.module import SPEC as EBA_PROCESSING
from app.modules.eba_public_analysis.module import SPEC as EBA_PUBLIC_ANALYSIS
from app.modules.eba_rules.module import SPEC as EBA_RULES

MODULES = [AUTH, EBA_INGEST, EBA_PROCESSING, EBA_PUBLIC_ANALYSIS, EBA_RULES, EBA_ML, BNM_VIEW]
