# Volatile recording-limit research on the Lumix G81

The author reported a recording longer than 30 minutes on one EU DMC-G81
running firmware V1.60. The observed change affected volatile camera state
and reverted after powering off.

The USB write entry points are disabled because their checks cannot establish
the model, firmware and region of the connected camera. Use the
[read-only checklist](SAFE-FLASH-PROTOCOL.md) for diagnostics.
