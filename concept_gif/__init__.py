"""concept-gif: turn a complex concept into a simple looping explainer GIF."""
from .schema import SpecError, Storyboard, load_spec, validate
from .renderer import LayoutError, render_gif
from .planner import plan, plan_offline

__version__ = "0.1.0"
__all__ = ["SpecError", "Storyboard", "load_spec", "validate", "LayoutError", "render_gif", "plan", "plan_offline", "__version__"]
