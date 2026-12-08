"""Built-in visual style presets and composable matte/grade/caption defaults."""
import re

HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
FADE_CURVES = ("qsin", "hsin", "esin", "log", "exp", "tri")
DENOISE_FILTERS = {
    "light": "afftdn=nr=8:nf=-30:tn=1",
    "medium": "afftdn=nr=12:nf=-26:tn=1",
}

AUDIO_DEFAULTS_NONE = {
    "location_highpass_hz": 0.0,
    "location_denoise": False,
    "room_tone_tail": 0.0,
    "music_target_lufs": None,
    "fade_curve": "qsin",
    "voice_carve_db": 0.0,
    "auto_duck": {
        "enabled": False,
        "depth_db": -8.0,
        "threshold_db": -28.0,
        "attack_ms": 40.0,
        "release_ms": 600.0,
    },
    "master_limiter": False,
    "master_lufs": None,
    "true_peak_db": -1.0,
}

GRADE_PRESETS = {
    "none": {},
    "filmic": {
        "contrast": 1.04,
        "saturation": 0.96,
        "warmth": 0.03,
        "fade_blacks": 0.025,
        "vignette": 0.16,
    },
    "airy": {
        "brightness": 0.03,
        "contrast": 0.96,
        "saturation": 0.92,
        "warmth": 0.02,
        "tint": -0.02,
        "fade_blacks": 0.075,
        "grain": 3,
    },
    "film": {
        "contrast": 1.05,
        "saturation": 0.90,
        "warmth": 0.08,
        "tint": -0.03,
        "fade_blacks": 0.08,
        "vignette": 0.28,
        "grain": 8,
    },
    "vivid": {
        "brightness": 0.01,
        "contrast": 1.07,
        "saturation": 1.08,
        "vignette": 0.12,
    },
}

MATTE_PRESETS = {
    "black": {"type": "solid", "color": "#000000", "margin": 0.0},
    "blur": {"type": "blur", "radius": 28, "dim": -0.18, "saturation": 0.82},
    "paper": {"type": "frame", "color": "#f4f1ea", "margin": 0.055},
    "charcoal": {"type": "frame", "color": "#141413", "margin": 0.045},
}

STYLE_PRESETS = {
    "editorial": {
        "matte": "charcoal",
        "grade": "filmic",
        "audio_edge_fade": 0.012,
        "audio": {
            "location_highpass_hz": 85.0,
            "music_target_lufs": -23.0,
            "fade_curve": "qsin",
            "voice_carve_db": -3.0,
            "auto_duck": {
                "enabled": True,
                "depth_db": -8.0,
                "threshold_db": -28.0,
                "attack_ms": 40.0,
                "release_ms": 600.0,
            },
            "master_limiter": True,
            "master_lufs": -15.0,
            "true_peak_db": -1.0,
        },
        "caption_style": {
            "style": "minimal",
            "position": "bottom-left",
            "font_role": "sans",
            "color": "#ffffff",
            "accent": "#e7d8c1",
            "fade": 0.25,
        },
    },
    "airy": {
        "matte": "paper",
        "grade": "airy",
        "audio_edge_fade": 0.015,
        "audio": {
            "location_highpass_hz": 75.0,
            "music_target_lufs": -22.0,
            "fade_curve": "qsin",
            "voice_carve_db": -2.5,
            "auto_duck": {
                "enabled": True,
                "depth_db": -7.0,
                "threshold_db": -28.0,
                "attack_ms": 60.0,
                "release_ms": 800.0,
            },
            "master_limiter": True,
            "master_lufs": -16.0,
            "true_peak_db": -1.0,
        },
        "caption_style": {
            "style": "minimal",
            "position": "bottom-left",
            "font_role": "serif",
            "color": "#faf8f4",
            "accent": "#e8dfd2",
            "fade": 0.35,
            "tracking": 0.06,
        },
    },
    "film": {
        "matte": "charcoal",
        "grade": "film",
        "audio_edge_fade": 0.015,
        "audio": {
            "location_highpass_hz": 90.0,
            "music_target_lufs": -22.0,
            "fade_curve": "qsin",
            "voice_carve_db": -3.0,
            "auto_duck": {
                "enabled": True,
                "depth_db": -8.0,
                "threshold_db": -28.0,
                "attack_ms": 45.0,
                "release_ms": 650.0,
            },
            "master_limiter": True,
            "master_lufs": -15.0,
            "true_peak_db": -1.0,
        },
        "caption_style": {
            "style": "stamp",
            "position": "bottom-right",
            "font_role": "mono",
            "color": "#f4e6c8",
            "accent": "#e4c28e",
            "fade": 0.22,
            "tracking": 0.08,
        },
    },
    "kinetic": {
        "matte": "blur",
        "grade": "vivid",
        "audio_edge_fade": 0.01,
        "audio": {
            "location_highpass_hz": 100.0,
            "music_target_lufs": -18.5,
            "fade_curve": "qsin",
            "voice_carve_db": -2.0,
            "auto_duck": {
                "enabled": True,
                "depth_db": -9.5,
                "threshold_db": -27.0,
                "attack_ms": 25.0,
                "release_ms": 350.0,
            },
            "master_limiter": True,
            "master_lufs": -14.0,
            "true_peak_db": -1.0,
        },
        "caption_style": {
            "style": "pill",
            "position": "bottom-left",
            "font_role": "sans",
            "color": "#ffffff",
            "accent": "#ffd79a",
            "fade": 0.18,
        },
    },
}


def validate_hex(value, label):
    if not isinstance(value, str) or not HEX_COLOR.match(value):
        raise ValueError(f"{label} must be a 6-digit hex color like #f4f1ea.")
    return value.lower()


def _copy_audio(cfg):
    out = dict(AUDIO_DEFAULTS_NONE)
    out.update(cfg)
    out["auto_duck"] = dict(cfg.get("auto_duck", AUDIO_DEFAULTS_NONE["auto_duck"]))
    return out


def normalize_denoise(val, label="location_denoise"):
    """Normalize a denoise setting to False, 'light', or 'medium'."""
    if val is None or val is False or val == "off" or val == "none":
        return False
    if val is True:
        return "light"
    if isinstance(val, str) and val in DENOISE_FILTERS:
        return val
    raise ValueError(f"{label} must be false, true, 'off', 'light', or 'medium'.")


def denoise_filter_expr(mode):
    mode = normalize_denoise(mode)
    return DENOISE_FILTERS.get(mode) if mode else None


def resolve_audio(spec, base=None):
    """Validate and merge top-level audio mixing and mastering settings."""
    out = _copy_audio(base if base is not None else AUDIO_DEFAULTS_NONE)
    if spec is None:
        return out
    if not isinstance(spec, dict):
        raise ValueError("audio must be an object.")

    def num_in(val, label, lo, hi):
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise ValueError(f"{label} must be a number.")
        val = float(val)
        if not (lo <= val <= hi):
            raise ValueError(f"{label} must be between {lo} and {hi}.")
        return val

    allowed = {
        "location_highpass_hz", "location_denoise", "room_tone_tail",
        "music_target_lufs", "fade_curve", "voice_carve_db", "auto_duck",
        "master_limiter", "master_lufs", "true_peak_db",
    }
    for key in spec:
        if key not in allowed:
            raise ValueError(f"Unknown audio parameter '{key}'.")

    if "location_highpass_hz" in spec:
        val = spec["location_highpass_hz"]
        if val is None or val == 0:
            out["location_highpass_hz"] = 0.0
        else:
            out["location_highpass_hz"] = num_in(val, "audio.location_highpass_hz", 20.0, 250.0)
    if "location_denoise" in spec:
        out["location_denoise"] = normalize_denoise(spec["location_denoise"], "audio.location_denoise")
    if "room_tone_tail" in spec:
        val = spec["room_tone_tail"]
        if val is None or val == 0:
            out["room_tone_tail"] = 0.0
        else:
            out["room_tone_tail"] = num_in(val, "audio.room_tone_tail", 0.0, 3.0)
    if "music_target_lufs" in spec:
        val = spec["music_target_lufs"]
        out["music_target_lufs"] = None if val is None else num_in(val, "audio.music_target_lufs", -40.0, -6.0)
    if "fade_curve" in spec and spec["fade_curve"] is not None:
        curve = spec["fade_curve"]
        if curve not in FADE_CURVES:
            raise ValueError(f"audio.fade_curve must be one of {', '.join(FADE_CURVES)}.")
        out["fade_curve"] = curve
    if "voice_carve_db" in spec and spec["voice_carve_db"] is not None:
        out["voice_carve_db"] = num_in(spec["voice_carve_db"], "audio.voice_carve_db", -12.0, 0.0)
    if "master_limiter" in spec and spec["master_limiter"] is not None:
        if not isinstance(spec["master_limiter"], bool):
            raise ValueError("audio.master_limiter must be true or false.")
        out["master_limiter"] = spec["master_limiter"]
    if "master_lufs" in spec:
        val = spec["master_lufs"]
        out["master_lufs"] = None if val is None else num_in(val, "audio.master_lufs", -28.0, -8.0)
        if out["master_lufs"] is not None:
            out["master_limiter"] = True
    if "true_peak_db" in spec and spec["true_peak_db"] is not None:
        out["true_peak_db"] = num_in(spec["true_peak_db"], "audio.true_peak_db", -6.0, -0.1)
        out["master_limiter"] = True

    if "auto_duck" in spec and spec["auto_duck"] is not None:
        duck = spec["auto_duck"]
        if isinstance(duck, bool):
            out["auto_duck"]["enabled"] = duck
        elif isinstance(duck, dict):
            duck_allowed = {"enabled", "depth_db", "threshold_db", "attack_ms", "release_ms"}
            for k in duck:
                if k not in duck_allowed:
                    raise ValueError(f"Unknown audio.auto_duck parameter '{k}'.")
            if "enabled" in duck:
                if not isinstance(duck["enabled"], bool):
                    raise ValueError("audio.auto_duck.enabled must be true or false.")
                out["auto_duck"]["enabled"] = duck["enabled"]
            else:
                out["auto_duck"]["enabled"] = True
            if "depth_db" in duck:
                out["auto_duck"]["depth_db"] = num_in(duck["depth_db"], "audio.auto_duck.depth_db", -20.0, -1.0)
            if "threshold_db" in duck:
                out["auto_duck"]["threshold_db"] = num_in(duck["threshold_db"], "audio.auto_duck.threshold_db", -50.0, -10.0)
            if "attack_ms" in duck:
                out["auto_duck"]["attack_ms"] = num_in(duck["attack_ms"], "audio.auto_duck.attack_ms", 5.0, 300.0)
            if "release_ms" in duck:
                out["auto_duck"]["release_ms"] = num_in(duck["release_ms"], "audio.auto_duck.release_ms", 80.0, 2500.0)
        else:
            raise ValueError("audio.auto_duck must be a boolean or an object.")
    return out


def resolve_style(plan):
    """Return resolved top-level defaults for matte, grade, caption_style, audio_edge_fade, and audio."""
    name = plan.get("style")
    if name is None or name == "none":
        base = {
            "matte": "black",
            "grade": "none",
            "audio_edge_fade": 0.0,
            "audio": _copy_audio(AUDIO_DEFAULTS_NONE),
            "caption_style": {"style": "box", "position": "bottom-left", "fade": 0.0},
        }
    else:
        if not isinstance(name, str) or name not in STYLE_PRESETS:
            choices = ", ".join(STYLE_PRESETS)
            raise ValueError(f"style must be one of {choices}, or omitted.")
        preset = STYLE_PRESETS[name]
        base = {
            "matte": preset["matte"],
            "grade": preset["grade"],
            "audio_edge_fade": preset["audio_edge_fade"],
            "audio": _copy_audio(preset["audio"]),
            "caption_style": dict(preset["caption_style"]),
        }

    if "matte" in plan and plan["matte"] is not None:
        base["matte"] = plan["matte"]
    if "grade" in plan and plan["grade"] is not None:
        base["grade"] = plan["grade"]
    if "audio_edge_fade" in plan and plan["audio_edge_fade"] is not None:
        base["audio_edge_fade"] = plan["audio_edge_fade"]
    if "audio" in plan and plan["audio"] is not None:
        base["audio"] = resolve_audio(plan["audio"], base["audio"])
    if "caption_style" in plan and plan["caption_style"] is not None:
        if not isinstance(plan["caption_style"], dict):
            raise ValueError("caption_style must be an object.")
        base["caption_style"] = {**base["caption_style"], **plan["caption_style"]}
    return base


def resolve_matte(spec):
    """Resolve a matte preset name or custom dict into a normalized config."""
    if spec is None:
        return dict(MATTE_PRESETS["black"])
    if isinstance(spec, str):
        if spec not in MATTE_PRESETS:
            choices = ", ".join(MATTE_PRESETS)
            raise ValueError(f"matte must be one of {choices}, or a custom object.")
        return dict(MATTE_PRESETS[spec])
    if not isinstance(spec, dict):
        raise ValueError("matte must be a preset name or an object.")
    kind = spec.get("type", "frame")
    if kind not in ("solid", "frame", "blur"):
        raise ValueError("matte.type must be solid, frame, or blur.")
    if kind == "blur":
        radius = float(spec.get("radius", 28))
        dim = float(spec.get("dim", -0.18))
        sat = float(spec.get("saturation", 0.82))
        if not (2 <= radius <= 80 and -0.6 <= dim <= 0.3 and 0 <= sat <= 1.5):
            raise ValueError("matte blur parameters are out of range.")
        return {"type": "blur", "radius": radius, "dim": dim, "saturation": sat}
    color = validate_hex(spec.get("color", "#000000"), "matte.color")
    margin = float(spec.get("margin", 0.05 if kind == "frame" else 0.0))
    if not (0.0 <= margin <= 0.2):
        raise ValueError("matte.margin must be between 0 and 0.2.")
    return {"type": kind, "color": color, "margin": margin}


def resolve_grade(spec):
    """Resolve a grade preset name or custom dict into normalized filter parameters."""
    if spec is None or spec == "none":
        return {}
    if isinstance(spec, str):
        if spec not in GRADE_PRESETS:
            choices = ", ".join(GRADE_PRESETS)
            raise ValueError(f"grade must be one of {choices}, or a custom object.")
        return dict(GRADE_PRESETS[spec])
    if not isinstance(spec, dict):
        raise ValueError("grade must be a preset name or an object.")
    params = {}
    if "preset" in spec and spec["preset"] is not None:
        preset = spec["preset"]
        if preset not in GRADE_PRESETS:
            choices = ", ".join(GRADE_PRESETS)
            raise ValueError(f"grade.preset must be one of {choices}.")
        params.update(GRADE_PRESETS[preset])
    bounds = {
        "brightness": (-0.5, 0.5),
        "contrast": (0.5, 1.8),
        "saturation": (0.0, 2.0),
        "gamma": (0.5, 2.0),
        "warmth": (-0.3, 0.3),
        "tint": (-0.3, 0.3),
        "fade_blacks": (0.0, 0.22),
        "vignette": (0.0, 0.65),
        "grain": (0.0, 25.0),
    }
    for key, value in spec.items():
        if key == "preset":
            continue
        if key not in bounds:
            raise ValueError(f"Unknown grade parameter '{key}'.")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"grade.{key} must be a number.")
        lo, hi = bounds[key]
        if not (lo <= value <= hi):
            raise ValueError(f"grade.{key} must be between {lo} and {hi}.")
        params[key] = float(value)
    return params


def grade_filters(spec):
    """Build an FFmpeg video filter chain for color grading and subtle texture."""
    params = resolve_grade(spec)
    if not params:
        return []
    chain = []
    eq_parts = []
    for key, default in (("brightness", 0.0), ("contrast", 1.0), ("saturation", 1.0), ("gamma", 1.0)):
        val = params.get(key, default)
        if abs(val - default) > 1e-4:
            eq_parts.append(f"{key}={val:.4f}")
    if eq_parts:
        chain.append("eq=" + ":".join(eq_parts))

    warmth = params.get("warmth", 0.0)
    tint = params.get("tint", 0.0)
    if abs(warmth) > 1e-4 or abs(tint) > 1e-4:
        rm = warmth * 0.65
        bm = -warmth * 0.75
        rh = warmth * 0.85
        bh = -warmth * 0.65
        gs = -tint * 0.65
        gm = -tint * 0.35
        chain.append(
            f"colorbalance=rm={rm:.4f}:bm={bm:.4f}:rh={rh:.4f}:bh={bh:.4f}:"
            f"gs={gs:.4f}:gm={gm:.4f}"
        )

    fade_blacks = params.get("fade_blacks", 0.0)
    if fade_blacks > 1e-4:
        # Lift shadows gently while preserving midtone and highlight anchoring.
        mid = 0.25 + fade_blacks * 0.35
        chain.append(f"curves=all='0/{fade_blacks:.4f} 0.25/{mid:.4f} 0.75/0.75 1/1'")

    vignette = params.get("vignette", 0.0)
    if vignette > 1e-4:
        # Subtle optical falloff; higher vignette maps to a wider angle up to ~PI/3.5.
        angle = 0.25 + vignette * 1.15
        chain.append(f"vignette=angle={angle:.4f}:eval=init")

    grain = params.get("grain", 0.0)
    if grain > 1e-4:
        strength = max(1, round(grain))
        chain.append(f"noise=alls={strength}:allf=t+u")
    return chain
