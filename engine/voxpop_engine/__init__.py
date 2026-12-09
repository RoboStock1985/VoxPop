"""VoxPop engine: the control process (FastAPI) and the GPU/NQ worker subprocesses.

Only the gpu_worker host modules may import torch; the control environment forbids it.
"""
