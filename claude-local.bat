@echo off
setlocal

:: --- CONNECTION SETTINGS ---
:: Point Claude to your local server (e.g., Ollama default is 11434)
set ANTHROPIC_BASE_URL=http://172.16.0.4:8000

:: Set a dummy API key (required to bypass the missing key check)
set ANTHROPIC_API_KEY=ollama

:: --- MODEL MAPPING ---
:: Force Claude to use your specific local model for all tasks.
:: Replace 'qwen2.5-coder:latest' with your exact local model name.
set ANTHROPIC_MODEL=Intel/Qwen3.5-122B-A10B-int4-AutoRound

:: Map internal "intelligence tiers" to your local model to prevent
:: the CLI from trying to find "claude-3-5-sonnet" and failing.
set ANTHROPIC_DEFAULT_MODEL=Intel/Qwen3.5-122B-A10B-int4-AutoRound
set ANTHROPIC_DEFAULT_HAIKU_MODEL=Intel/Qwen3.5-122B-A10B-int4-AutoRound
set ANTHROPIC_DEFAULT_SONNET_MODEL=Intel/Qwen3.5-122B-A10B-int4-AutoRound

:: --- START CLAUDE ---
echo Starting Claude CLI with Local LLM...
claude

endlocal
