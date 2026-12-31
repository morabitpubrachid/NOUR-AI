"""Pick a local Qwen model for this machine and print the llama-server command: python models.py [--ram GB]"""

import argparse
import os
import sys

# (minimum RAM in GB, Hugging Face repo, note). Every one of them reads images as well as text.
TIERS = [
	(32, 'unsloth/Qwen3.5-35B-A3B-GGUF:Q4_K_M', 'large multimodal expert model; allow roughly 22 GB for the quantized weights'),
	(16, 'unsloth/Qwen3.5-9B-GGUF:Q4_K_M', 'good for multi-step tasks'),
	(8, 'unsloth/Qwen3.5-4B-GGUF:Q4_K_M', 'a balance for ordinary laptops and strong phones'),
	(0, 'unsloth/Qwen3.5-2B-GGUF:Q4_K_M', 'small; expect mistakes on long tasks'),
]


def total_ram_gb():
	if sys.platform == 'win32':
		import ctypes

		kilobytes = ctypes.c_ulonglong()
		ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kilobytes))
		return kilobytes.value / 1024 / 1024
	return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 1024**3


def pick(ram):
	# Phones and PCs report a little less than the number on the box.
	return next(tier for tier in TIERS if ram >= tier[0] * 0.9)


if __name__ == '__main__':
	parser = argparse.ArgumentParser()
	parser.add_argument('--ram', type=float)
	parser.add_argument('--repo-only', action='store_true')
	ram = parser.parse_args().ram or total_ram_gb()
	_, repo, note = pick(ram)
	if parser.parse_args().repo_only:
		print(repo)
	else:
		print(f'RAM: {ram:.0f} GB -> {repo} ({note})')
		print(f'llama-server -hf {repo} --host 127.0.0.1 --port 8080 -c 8192 --jinja')
