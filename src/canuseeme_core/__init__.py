"""Shared core for canuseeme (talking robots) and canuseeme_mini (silent robots).

The deterministic brain lives here: world model, action catalog, safety
policies, task executor and robot adapters. The AI models (STT, TTS, LLM,
vision) are pluggable components the brain coordinates.
"""
