"""Registry of job sources. config/sources.yaml decides which are enabled."""
from .ats import ATSBoards
from .cutshort import Cutshort
from .instahyre import Instahyre
from .linkedin import LinkedIn
from .naukri import Naukri
from .yc import YCJobs

REGISTRY = {cls.name: cls for cls in (ATSBoards, LinkedIn, Instahyre, Cutshort, YCJobs, Naukri)}
