#!/usr/bin/env python3
"""Render a ZMK keymap and physical layout as SVG diagrams."""

from __future__ import annotations

import argparse
import html
import json
import re
from dataclasses import dataclass
from pathlib import Path


KEY_LABELS = {
    "TAB": "Tab",
    "BSPC": "Backspace",
    "ENTER": "Enter",
    "RET": "Enter",
    "ESC": "Esc",
    "SPACE": "Space",
    "LCTRL": "Ctrl",
    "RCTRL": "Ctrl",
    "LALT": "Alt",
    "RALT": "Alt",
    "LGUI": "Gui",
    "RGUI": "Gui",
    "LSHFT": "Shift",
    "RSHFT": "Shift",
    "DEL": "Delete",
    "GRAVE": "`",
    "SQT": "'",
    "COMMA": ",",
    "DOT": ".",
    "SLASH": "/",
    "BSLH": "\\",
    "SEMI": ";",
    "MINUS": "-",
    "EQUAL": "=",
    "LBKT": "[",
    "RBKT": "]",
    "NUBS": "\\",
    "QMARK": "?",
    "PG_UP": "PgUp",
    "PG_DN": "PgDn",
    "HOME": "Home",
    "END": "End",
    "UP": "Up",
    "DOWN": "Down",
    "LEFT": "Left",
    "RIGHT": "Right",
    "C_VOL_DN": "Vol-",
    "C_VOL_UP": "Vol+",
    "SCRL_LEFT": "Scroll L",
    "SCRL_RIGHT": "Scroll R",
    "SCRL_DOWN": "Scroll D",
    "SCRL_UP": "Scroll U",
    "OUT_BLE": "BLE",
    "BT_CLR": "BT Clear",
    "BT_CLR_ALL": "BT Clear All",
    "LCLK": "Left Click",
    "RCLK": "Right Click",
    "MCLK": "Middle Click",
}

for number in range(10):
    KEY_LABELS[f"N{number}"] = str(number)


RIGHT_HALF_DRAWING_OFFSET = 430
KEY_SIZE = 100
KEY_DRAWING_GAP = 8
THUMB_KEY_WIDTH = KEY_SIZE
THUMB_KEY_SPACING = 100


@dataclass
class Layer:
    name: str
    bindings: list[list[str]]
    sensor_bindings: list[str]


@dataclass
class Combo:
    name: str
    positions: list[int]
    binding: str


@dataclass
class KeyPosition:
    x: float
    y: float
    w: float
    h: float
    rotation: float = 0
    rx: float = 0
    ry: float = 0


@dataclass
class DeviceVariant:
    name: str
    output_suffix: str
    left_pointing: str
    left_pointing_action: str
    right_pointing: str
    right_pointing_action: str


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//.*", "", text)


def find_named_blocks(text: str, parent_name: str) -> list[tuple[str, str]]:
    parent_match = re.search(rf"\b{re.escape(parent_name)}\s*\{{", text)
    if not parent_match:
        return []
    parent_body, _ = read_braced_body(text, parent_match.end() - 1)

    blocks: list[tuple[str, str]] = []
    index = 0
    while index < len(parent_body):
        match = re.search(r"([A-Za-z0-9_]+)\s*\{", parent_body[index:])
        if not match:
            break
        name = match.group(1)
        brace_index = index + match.end() - 1
        body, end_index = read_braced_body(parent_body, brace_index)
        blocks.append((name, body))
        index = end_index
    return blocks


def read_braced_body(text: str, open_brace_index: int) -> tuple[str, int]:
    depth = 0
    for index in range(open_brace_index, len(text)):
        if text[index] == "{":
            depth += 1
            if depth == 1:
                body_start = index + 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[body_start:index], index + 1
    raise ValueError("Unclosed brace while parsing keymap")


def extract_angle_property(body: str, property_name: str) -> str | None:
    match = re.search(rf"\b{re.escape(property_name)}\s*=\s*<(?P<value>.*?)>\s*;", body, re.S)
    if not match:
        return None
    return match.group("value")


def tokenize(value: str) -> list[str]:
    return re.findall(r"[^\s<>;]+", value)


def split_bindings(value: str) -> list[list[str]]:
    tokens = tokenize(value)
    bindings: list[list[str]] = []
    current: list[str] = []

    for token in tokens:
        if token.startswith("&") and current:
            bindings.append(current)
            current = [token]
        else:
            current.append(token)
    if current:
        bindings.append(current)
    return bindings


def parse_layers(keymap_text: str) -> list[Layer]:
    layers: list[Layer] = []
    clean_text = strip_comments(keymap_text)
    for name, body in find_named_blocks(clean_text, "keymap"):
        bindings_value = extract_angle_property(body, "bindings")
        if not bindings_value:
            continue
        sensor_value = extract_angle_property(body, "sensor-bindings")
        sensor_bindings = []
        if sensor_value:
            sensor_bindings = [format_binding(binding) for binding in split_bindings(sensor_value)]
        layers.append(Layer(name=name, bindings=split_bindings(bindings_value), sensor_bindings=sensor_bindings))
    return layers


def parse_combos(keymap_text: str) -> list[Combo]:
    combos: list[Combo] = []
    clean_text = strip_comments(keymap_text)
    for name, body in find_named_blocks(clean_text, "combos"):
        positions_value = extract_angle_property(body, "key-positions")
        binding_value = extract_angle_property(body, "bindings")
        if not positions_value or not binding_value:
            continue
        positions = [int(token) for token in tokenize(positions_value) if token.isdigit()]
        bindings = split_bindings(binding_value)
        combos.append(Combo(name=name, positions=positions, binding=format_binding(bindings[0]) if bindings else ""))
    return combos


def format_key(token: str) -> str:
    if token.startswith("LA(") and token.endswith(")"):
        return f"Alt+{format_key(token[3:-1])}"
    if token.startswith("LG(") and token.endswith(")"):
        return f"Gui+{format_key(token[3:-1])}"
    if token.startswith("LC(") and token.endswith(")"):
        return f"Ctrl+{format_key(token[3:-1])}"
    if token.startswith("LS(") and token.endswith(")"):
        return f"Shift+{format_key(token[3:-1])}"
    return KEY_LABELS.get(token, token)


def format_binding(binding: list[str]) -> str:
    if not binding:
        return ""
    behavior = binding[0]
    args = binding[1:]

    if behavior == "&trans":
        return "transparent"
    if behavior == "&none":
        return "none"
    if behavior == "&kp" and args:
        return format_key(args[0])
    if behavior == "&mo" and args:
        return f"Layer {args[0]}"
    if behavior == "&to" and args:
        return f"To layer {args[0]}"
    if behavior == "&tog" and args:
        return f"Toggle {args[0]}"
    if behavior == "&bt" and args:
        if args[0] == "BT_SEL" and len(args) > 1:
            return f"BT {args[1]}"
        return format_key(" ".join(args))
    if behavior == "&out" and args:
        return format_key(args[0])
    if behavior == "&mkp" and args:
        return format_key(args[0])
    if behavior.startswith("&ec_ms") and len(args) >= 2:
        return f"{format_key(args[0])} / {format_key(args[1])}"
    if behavior == "&inc_dec_kp" and len(args) >= 2:
        return f"{format_key(args[0])} / {format_key(args[1])}"

    rendered = " ".join([behavior.removeprefix("&"), *args])
    return rendered.strip()


def load_qmk_layout(path: Path) -> list[KeyPosition]:
    with path.open() as file:
        data = json.load(file)
    layouts = data.get("layouts", {})
    if not layouts:
        raise ValueError(f"No layouts found in {path}")
    first_layout = next(iter(layouts.values()))
    return [
        KeyPosition(x=key["x"] * 100, y=key["y"] * 100, w=100, h=100)
        for key in first_layout["layout"]
    ]


def load_physical_layout(path: Path) -> list[KeyPosition]:
    text = strip_comments(path.read_text())
    entries = re.findall(
        r"&key_physical_attrs\s+"
        r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+"
        r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+"
        r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)",
        text,
    )
    if not entries:
        raise ValueError(f"No key_physical_attrs entries found in {path}")

    return [
        KeyPosition(
            w=float(width),
            h=float(height),
            x=float(x),
            y=float(y),
            rotation=float(rotation),
            rx=float(rx),
            ry=float(ry),
        )
        for width, height, x, y, rotation, rx, ry in entries
    ]


def load_layout(physical_layout_path: Path | None, fallback_layout_path: Path) -> tuple[list[KeyPosition], str]:
    if physical_layout_path and physical_layout_path.exists():
        return load_physical_layout(physical_layout_path), str(physical_layout_path)
    return load_qmk_layout(fallback_layout_path), str(fallback_layout_path)


def parse_variants(value: str) -> list[DeviceVariant]:
    variants = []
    for name in [part.strip().lower() for part in value.split(",") if part.strip()]:
        if name in {"actual", "sosho", "mixed"}:
            variants.append(
                DeviceVariant(
                    name="sosho",
                    output_suffix="",
                    left_pointing="Trackpad",
                    left_pointing_action="Pointer move, X inverted",
                    right_pointing="Trackball",
                    right_pointing_action="Pointer move, X/Y inverted",
                )
            )
        elif name == "trackpad":
            variants.append(
                DeviceVariant(
                    name="trackpad",
                    output_suffix="trackpad",
                    left_pointing="Trackpad",
                    left_pointing_action="Pointer move, X inverted",
                    right_pointing="Trackpad",
                    right_pointing_action="Pointer move, Y inverted",
                )
            )
        elif name == "trackball":
            variants.append(
                DeviceVariant(
                    name="trackball",
                    output_suffix="trackball",
                    left_pointing="Trackball",
                    left_pointing_action="Pointer move",
                    right_pointing="Trackball",
                    right_pointing_action="Pointer move, X/Y inverted",
                )
            )
        elif name in {"none", "keys"}:
            variants.append(
                DeviceVariant(
                    name="keys",
                    output_suffix="keys",
                    left_pointing="",
                    left_pointing_action="",
                    right_pointing="",
                    right_pointing_action="",
                )
            )
        else:
            raise ValueError(f"Unknown variant: {name}")
    if not variants:
        raise ValueError("At least one variant is required")
    return variants


def wrap_label(label: str, max_chars: int = 11) -> list[str]:
    if len(label) <= max_chars:
        return [label]
    if " " in label:
        lines: list[str] = []
        current = ""
        for part in label.split():
            candidate = f"{current} {part}".strip()
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = part
        if current:
            lines.append(current)
        return lines[:3]
    return [label[:max_chars], label[max_chars : max_chars * 2]]


def fit_key_label(label: str, key_w: float, key_h: float) -> tuple[list[str], int]:
    max_chars = max(4, int(key_w / 5.2))
    lines = wrap_label(label, max_chars)
    longest = max((len(line) for line in lines), default=1)

    size_by_width = int((key_w - 10) / max(longest * 0.58, 1))
    size_by_height = int((key_h - 12) / max(len(lines) * 1.18, 1))
    size = min(13, size_by_width, size_by_height)
    return lines, max(7, size)


def svg_text(x: float, y: float, lines: list[str], size: int, weight: int = 500) -> str:
    escaped = [html.escape(line) for line in lines]
    if not escaped:
        return ""
    tspans = []
    start_y = y - ((len(escaped) - 1) * size * 0.6)
    for index, line in enumerate(escaped):
        tspans.append(
            f'<tspan x="{x:.1f}" y="{start_y + index * size * 1.18:.1f}">{line}</tspan>'
        )
    return (
        f'<text text-anchor="middle" font-family="Inter, Arial, sans-serif" '
        f'font-size="{size}" font-weight="{weight}" fill="#1f2937">{"".join(tspans)}</text>'
    )


def encoder_centers(layout: list[KeyPosition]) -> tuple[float, float]:
    left_keys = [key for key in layout if key.x < 600]
    right_keys = [key for key in layout if key.x >= 600]
    left_inner_key = layout[29] if len(layout) > 29 else max(left_keys, key=lambda key: key.x)
    right_inner_key = layout[30] if len(layout) > 30 else min(right_keys, key=lambda key: key.x)
    gap_left = left_inner_key.x + left_inner_key.w
    gap_right = right_inner_key.x
    gap_width = gap_right - gap_left
    return gap_left + gap_width * 0.10, gap_left + gap_width * 0.90


def adjusted_layout_for_diagram(layout: list[KeyPosition]) -> list[KeyPosition]:
    adjusted = [KeyPosition(**vars(key)) for key in layout]
    if len(adjusted) <= 41:
        return adjusted

    for key in adjusted:
        if key.x >= 700:
            key.x += RIGHT_HALF_DRAWING_OFFSET
            key.rx += RIGHT_HALF_DRAWING_OFFSET

    left_encoder_x, right_encoder_x = encoder_centers(adjusted)
    thumb_y = max(adjusted[index].y for index in range(38, 42))
    thumb_centers = [
        left_encoder_x,
        left_encoder_x + THUMB_KEY_SPACING,
        right_encoder_x - THUMB_KEY_SPACING,
        right_encoder_x,
    ]
    for index, center_x in zip(range(38, 42), thumb_centers):
        adjusted[index].x = center_x - THUMB_KEY_WIDTH / 2
        adjusted[index].y = thumb_y
        adjusted[index].w = THUMB_KEY_WIDTH
    return adjusted


def compact_action(label: str) -> str:
    replacements = {
        "Scroll L / Scroll R": "Scroll L/R",
        "Scroll D / Scroll U": "Scroll D/U",
        "Vol- / Vol+": "Vol-/Vol+",
        "not assigned on this layer": "unassigned",
    }
    return replacements.get(label, label)


def render_encoder(cx: float, cy: float, label: str, action: str) -> list[str]:
    key_w = KEY_SIZE * 0.62 - KEY_DRAWING_GAP
    key_h = KEY_SIZE * 0.62 - KEY_DRAWING_GAP
    x = cx - key_w / 2
    y = cy - key_h / 2
    action_lines, action_size = fit_key_label(compact_action(action), key_w, key_h - 14)
    return [
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{key_w:.1f}" height="{key_h:.1f}" rx="7" fill="#fff7ed" stroke="#fb923c" stroke-width="1.4"/>',
        f'<circle cx="{cx:.1f}" cy="{cy - 10:.1f}" r="12" fill="#ffedd5" stroke="#fb923c" stroke-width="1.7"/>',
        f'<path d="M {cx:.1f} {cy - 18:.1f} L {cx + 4:.1f} {cy - 12:.1f} L {cx - 4:.1f} {cy - 12:.1f} Z" fill="#f97316"/>',
        svg_text(cx, cy - 5, [label], 8, 700),
        svg_text(cx, cy + 15, action_lines, min(action_size, 8), 600),
    ]


def render_trackpad(x: float, y: float, w: float, h: float, label: str, action: str) -> list[str]:
    cx = x + w / 2
    return [
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="10" fill="#eef2ff" stroke="#818cf8" stroke-width="2"/>',
        f'<path d="M {x + 15:.1f} {y + 20:.1f} C {x + 34:.1f} {y + 8:.1f}, {x + w - 34:.1f} {y + 8:.1f}, {x + w - 15:.1f} {y + 20:.1f}" fill="none" stroke="#a5b4fc" stroke-width="2"/>',
        f'<circle cx="{cx - 14:.1f}" cy="{y + h - 19:.1f}" r="4" fill="#6366f1"/>',
        f'<circle cx="{cx:.1f}" cy="{y + h - 24:.1f}" r="4" fill="#6366f1"/>',
        f'<circle cx="{cx + 14:.1f}" cy="{y + h - 19:.1f}" r="4" fill="#6366f1"/>',
        svg_text(cx, y + h / 2 + 4, [label], 12, 700),
        svg_text(cx, y + h + 18, wrap_label(action, 18), 10, 500),
    ]


def render_trackball(cx: float, cy: float, radius: float, label: str, action: str) -> list[str]:
    return [
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="#ecfeff" stroke="#06b6d4" stroke-width="2"/>',
        f'<circle cx="{cx - radius * 0.25:.1f}" cy="{cy - radius * 0.28:.1f}" r="{radius * 0.32:.1f}" fill="#cffafe" stroke="#67e8f9" stroke-width="1.2"/>',
        f'<path d="M {cx - radius * 0.58:.1f} {cy + radius * 0.12:.1f} C {cx - radius * 0.16:.1f} {cy + radius * 0.42:.1f}, {cx + radius * 0.20:.1f} {cy + radius * 0.43:.1f}, {cx + radius * 0.58:.1f} {cy + radius * 0.12:.1f}" fill="none" stroke="#0891b2" stroke-width="1.8"/>',
        svg_text(cx, cy + radius + 18, [label], 12, 700),
        svg_text(cx, cy + radius + 38, wrap_label(action, 18), 10, 500),
    ]


def render_devices(
    layout: list[KeyPosition],
    variant: DeviceVariant,
    layer: Layer,
    scale: float,
    margin: int,
    title_h: int,
    min_x: float,
    min_y: float,
) -> list[str]:
    left_keys = [key for key in layout if key.x < 600]
    right_keys = [key for key in layout if key.x >= 600]
    if not left_keys or not right_keys:
        return []

    def sx(value: float) -> float:
        return margin + (value - min_x) * scale

    def sy(value: float) -> float:
        return margin + title_h + (value - min_y) * scale

    def group_center(indexes: range, fallback_keys: list[KeyPosition]) -> float:
        group = [layout[index] for index in indexes if index < len(layout)]
        if not group:
            group = fallback_keys
        return sx((min(key.x for key in group) + max(key.x + key.w for key in group)) / 2)

    left_device_center_x = group_center(range(26, 30), left_keys)
    right_device_center_x = group_center(range(30, 34), right_keys)
    row_three_keys = [key for key in layout if key.y == 200]
    encoder_y = sy((min(key.y for key in row_three_keys) + 50) if row_three_keys else left_keys[-1].y + 50)
    left_encoder_raw_x, right_encoder_raw_x = encoder_centers(layout)
    left_encoder_x = sx(left_encoder_raw_x)
    right_encoder_x = sx(right_encoder_raw_x)
    bottom_row_key = layout[36] if len(layout) > 36 else max(layout, key=lambda key: key.y)
    device_y = sy(bottom_row_key.y) + KEY_DRAWING_GAP / 2
    parts: list[str] = []

    if variant.left_pointing == "Trackpad":
        parts.extend(render_trackpad(left_device_center_x - 82, device_y, 164, 94, "Trackpad", variant.left_pointing_action))
    elif variant.left_pointing == "Trackball":
        parts.extend(render_trackball(left_device_center_x, device_y + 47, 47, "Trackball", variant.left_pointing_action))

    if variant.right_pointing == "Trackpad":
        parts.extend(render_trackpad(right_device_center_x - 82, device_y, 164, 94, "Trackpad", variant.right_pointing_action))
    elif variant.right_pointing == "Trackball":
        parts.extend(render_trackball(right_device_center_x, device_y + 47, 47, "Trackball", variant.right_pointing_action))

    parts.extend(render_encoder(left_encoder_x, encoder_y, "L", sensor_action(layer, 0)))
    parts.extend(render_encoder(right_encoder_x, encoder_y, "R", sensor_action(layer, 1)))
    return parts


def sensor_action(layer: Layer, index: int) -> str:
    if index < len(layer.sensor_bindings):
        return layer.sensor_bindings[index]
    return "not assigned on this layer"


def render_svg(
    layer: Layer,
    layout: list[KeyPosition],
    combos: list[Combo],
    layout_source: str,
    variant: DeviceVariant,
) -> str:
    layout = adjusted_layout_for_diagram(layout)
    scale = 0.62
    margin = 32
    title_h = 58
    device_h = 190 if variant.name != "keys" else 0
    footer_h = device_h + (118 if combos or layer.sensor_bindings else 52)
    min_x = min(key.x for key in layout)
    min_y = min(key.y for key in layout)
    max_x = max(key.x + key.w for key in layout)
    max_y = max(key.y + key.h for key in layout)
    width = int((max_x - min_x) * scale + margin * 2)
    height = int((max_y - min_y) * scale + margin * 2 + title_h + footer_h)
    combo_positions = {position for combo in combos for position in combo.positions}

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<style>text{letter-spacing:0}.muted{fill:#6b7280}.small{font-size:12px}</style>",
        '<rect width="100%" height="100%" fill="#f8fafc"/>',
        f'<text x="{margin}" y="36" font-family="Inter, Arial, sans-serif" font-size="24" font-weight="700" fill="#111827">{html.escape(layer.name)}</text>',
        f'<text x="{margin}" y="56" font-family="Inter, Arial, sans-serif" font-size="13" fill="#6b7280">Generated from config/sosho.keymap and {html.escape(layout_source)}</text>',
    ]

    for position, key in enumerate(layout):
        binding = layer.bindings[position] if position < len(layer.bindings) else []
        label = format_binding(binding)
        transparent = label == "transparent"
        key_gap = KEY_DRAWING_GAP
        x = margin + (key.x - min_x) * scale + key_gap / 2
        y = margin + title_h + (key.y - min_y) * scale + key_gap / 2
        key_w = key.w * scale - key_gap
        key_h = key.h * scale - key_gap
        fill = "#ffffff"
        stroke = "#d1d5db"
        if transparent:
            fill = "#eef2f7"
            stroke = "#cbd5e1"
        elif label.startswith("Layer") or label.startswith("Toggle") or label.startswith("To layer"):
            fill = "#ecfeff"
            stroke = "#22d3ee"
        elif label.startswith("BT") or label == "BLE":
            fill = "#f0fdf4"
            stroke = "#4ade80"

        transform = ""
        if key.rotation:
            rotate_x = margin + (key.rx - min_x) * scale
            rotate_y = margin + title_h + (key.ry - min_y) * scale
            transform = f' transform="rotate({key.rotation:.1f} {rotate_x:.1f} {rotate_y:.1f})"'
        parts.append(f"<g{transform}>")
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{key_w:.1f}" height="{key_h:.1f}" rx="7" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>'
        )
        label_lines, label_size = fit_key_label(label, key_w, key_h)
        parts.append(svg_text(x + key_w / 2, y + key_h / 2 + 4, label_lines, label_size))
        parts.append(
            f'<text x="{x + 6:.1f}" y="{y + 14:.1f}" font-family="Inter, Arial, sans-serif" font-size="9" fill="#94a3b8">{position}</text>'
        )
        if position in combo_positions:
            parts.append(
                f'<circle cx="{x + key_w - 10:.1f}" cy="{y + 10:.1f}" r="5" fill="#f97316"/>'
            )
        parts.append("</g>")

    parts.extend(render_devices(layout, variant, layer, scale, margin, title_h, min_x, min_y))

    footer_y = margin + title_h + (max_y - min_y) * scale + device_h + 22
    device_text = (
        f"Pointing: Left {variant.left_pointing} -> {variant.left_pointing_action}; "
        f"Right {variant.right_pointing} -> {variant.right_pointing_action}"
    )
    if variant.name != "keys":
        parts.append(
            f'<text x="{margin}" y="{footer_y}" font-family="Inter, Arial, sans-serif" font-size="13" fill="#374151"><tspan font-weight="700">Devices:</tspan> {html.escape(device_text)}</text>'
        )
        footer_y += 22
    encoder_text = f"Encoders: Left -> {sensor_action(layer, 0)}; Right -> {sensor_action(layer, 1)}"
    parts.append(
        f'<text x="{margin}" y="{footer_y}" font-family="Inter, Arial, sans-serif" font-size="13" fill="#374151"><tspan font-weight="700">Layer actions:</tspan> {html.escape(encoder_text)}</text>'
    )
    footer_y += 24

    if combos:
        parts.append(
            f'<text x="{margin}" y="{footer_y}" font-family="Inter, Arial, sans-serif" font-size="13" font-weight="700" fill="#374151">Combos</text>'
        )
        for index, combo in enumerate(combos):
            label = f"{combo.name}: {'+'.join(str(pos) for pos in combo.positions)} -> {combo.binding}"
            parts.append(
                f'<text x="{margin}" y="{footer_y + 20 + index * 18}" font-family="Inter, Arial, sans-serif" font-size="12" fill="#4b5563">{html.escape(label)}</text>'
            )

    parts.append("</svg>")
    return "\n".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render ZMK keymap layers as SVG files.")
    parser.add_argument("--keymap", default="config/sosho.keymap", type=Path)
    parser.add_argument("--layout", default="boards/shields/sosho/sosho.layout.json", type=Path)
    parser.add_argument("--physical-layout", default="boards/shields/sosho/sosho-layouts.dtsi", type=Path)
    parser.add_argument("--out-dir", default="keymap-drawings", type=Path)
    parser.add_argument(
        "--variants",
        default="actual",
        help="Comma-separated variants to render: actual, trackpad, trackball, keys",
    )
    args = parser.parse_args()

    keymap_text = args.keymap.read_text()
    layers = parse_layers(keymap_text)
    if not layers:
        raise SystemExit(f"No keymap layers found in {args.keymap}")
    layout, layout_source = load_layout(args.physical_layout, args.layout)
    combos = parse_combos(keymap_text)
    variants = parse_variants(args.variants)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for stale_svg in args.out_dir.glob("*.svg"):
        stale_svg.unlink()
    for variant in variants:
        for layer in layers:
            suffix = f"_{variant.output_suffix}" if variant.output_suffix else ""
            output = args.out_dir / f"{layer.name}{suffix}.svg"
            output.write_text(render_svg(layer, layout, combos, layout_source, variant), encoding="utf-8")
            print(output)


if __name__ == "__main__":
    main()
