"""Render the original hybrid animation shot sequence locally."""
from render_bridge_short import main

LINES = (
    "When the keeper reached the top of the tower, the lamp was cold.",
    "She pulled the brass lever. For a moment, nothing happened.",
    "Then the lantern caught, and the light swept across the dunes.",
)

if __name__ == "__main__":
    main(scene_file="hybrid_keeper.html", lines=LINES, sources=[],
         output_name="The-Keepers-Light.mp4", default_output="data/hybrid-a",
         min_duration=8)
