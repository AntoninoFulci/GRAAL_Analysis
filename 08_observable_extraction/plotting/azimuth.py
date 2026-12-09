"""Keep the optional observable definition visible on extracted-result plots."""
from observable_extraction.core.kinematics import validate_azimuth_policy


def label_azimuth_policy(figure, azimuth_policy="pair_sum"):
    policy = validate_azimuth_policy(azimuth_policy)
    if policy != "pair_sum":
        title = figure._suptitle.get_text() if figure._suptitle is not None else ""
        figure.suptitle(f"Azimuth: {policy} (response diagnostic)\n{title}", fontsize=9)
