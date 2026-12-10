"""Spracherkennungsmodelle: Herkunft, Downloadgröße und ob sie schon auf dem Rechner liegen."""
import os
import sys

# Größen der Dateien, die beim ersten Mal geladen werden (GB, gerundet).
_CT2 = {
    "large-v3": ("Systran/faster-whisper-large-v3", 3.1),
    "turbo": ("mobiuslabsgmbh/faster-whisper-large-v3-turbo", 1.6),
    "medium": ("Systran/faster-whisper-medium", 1.5),
    "small": ("Systran/faster-whisper-small", 0.5),
}
_MLX = {
    "large-v3": ("mlx-community/whisper-large-v3-mlx", 3.1),
    "turbo": ("mlx-community/whisper-large-v3-turbo", 1.6),
    "medium": ("mlx-community/whisper-medium-mlx", 1.5),
    "small": ("mlx-community/whisper-small-mlx", 0.5),
}


def nur_lokal_vorbereiten():
    """Schaltet Nutzungsstatistiken von Bibliotheken ab. Muss vor deren Import laufen."""
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["DO_NOT_TRACK"] = "1"


def grafik_vorhanden():
    """True, wenn eine nutzbare NVIDIA-Karte bzw. am Mac ein Apple-Chip da ist."""
    try:
        if sys.platform == "darwin":
            import mlx.core
            return bool(mlx.core.metal.is_available())
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def empfohlenes_modell(grafik=None):
    """large-v3 braucht eine Grafikkarte oder einen Apple-Chip, sonst genügt small."""
    return "turbo" if (grafik_vorhanden() if grafik is None else grafik) else "small"


def quelle(name, mlx=None):
    """(Hugging-Face-Ablage, Größe in GB) oder (Name, None) bei einem eigenen Modell."""
    if mlx is None:
        mlx = sys.platform == "darwin" and grafik_vorhanden()
    return (_MLX if mlx else _CT2).get(name, (name, None))


def lokaler_ordner(name, mlx=None):
    """Ordner des vollständig geladenen Modells oder None. Geht nie ins Netz."""
    if os.path.isdir(name):
        return name
    ablage, _groesse = quelle(name, mlx)
    if "/" not in ablage:
        return None
    try:
        from huggingface_hub import snapshot_download
        # Nur die Dateien verlangen, die das Laden braucht: Caches von faster-whisper
        # enthalten kein README/.gitattributes, neuere huggingface_hub werten das sonst
        # als unvollständig (IncompleteSnapshotError) und fragen fälschlich nach dem Download.
        ordner = snapshot_download(ablage, local_files_only=True, allow_patterns=[
            "*.json", "*.bin", "*.txt", "*.npz", "*.safetensors", "vocabulary.*"])
    except Exception:
        return None
    gewichte = ("model.bin", "weights.npz", "weights.safetensors", "model.safetensors")
    return ordner if any(os.path.exists(os.path.join(ordner, g)) for g in gewichte) else None


def download_frage(name, mlx=None):
    """Text für die Rückfrage vor dem ersten Laden, leer wenn nichts zu laden ist."""
    if lokaler_ordner(name, mlx):
        return ""
    ablage, groesse = quelle(name, mlx)
    umfang = ("rund %.1f GB" % groesse).replace(".", ",") if groesse else "mehrere GB"
    return (f"Das Erkennungsmodell „{name}“ ist noch nicht auf diesem Rechner.\n\n"
            f"Einmalig werden {umfang} von huggingface.co ({ablage}) geladen. "
            "Danach läuft die Erkennung ohne Internet. Ton und Text werden dabei nicht "
            "übertragen.\n\nJetzt laden?")
