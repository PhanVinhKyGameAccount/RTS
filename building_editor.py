"""Editable building footprints, measured in map tiles as (width, height)."""

BUILDING_SIZES: dict[str, tuple[int, int]] = {
	"house": (1, 1),
	"barracks": (2, 1),
	"archery_range": (2, 1),
	"town_center": (3, 2),
	"workshop": (2, 2),
}
