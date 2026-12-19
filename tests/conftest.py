import os

# app.api загружает .env при импорте. Заданную здесь переменную он не перезапишет,
# поэтому тесты остаются на FakeLLM, даже если в .env стоит gemini.
os.environ["LLM_PROVIDER"] = "fake"
