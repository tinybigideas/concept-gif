"""concept-gif: turn a complex concept into a simple looping explainer GIF."""
from .catalog import default_spec, list_templates
from .graph import GraphSpec, validate_graph
from .planner import plan, plan_offline
from .renderer import LayoutError, render_gif
from .schema import SpecError, Storyboard, load_spec, validate

__version__ = "0.2.0"
__all__ = [
    "GraphSpec",
    "LayoutError",
    "SpecError",
    "Storyboard",
    "__version__",
    "default_spec",
    "list_templates",
    "load_spec",
    "plan",
    "plan_offline",
    "render_gif",
    "validate",
    "validate_graph",
]
