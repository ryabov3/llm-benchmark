from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    gigachat_credentials: str = ""
    gigachat_scope: str = "GIGACHAT_API_PERS"
    gigachat_model: str = "GigaChat-2"
    gigachat_verify_ssl_certs: bool = False

    ollama_base_url: str = "http://localhost:11434"
    default_temperature: float = 0.3
    max_file_chars: int = 18000

    sample_files_dir: str = str(Path(__file__).resolve().parents[2] / "sample_files")
    database_path: str = str(Path(__file__).resolve().parents[1] / "data" / "benchmark.db")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()


SYSTEM_PROMPT = """Ты — промышленный ИИ-ассистент для подготовки технических заданий (ТЗ) и технических запросов в металлургическом/промышленном производстве.

Твоя задача — помочь технологу в режиме диалога сформировать качественное, структурированное ТЗ для инженеров и проектировщиков.

Ты совмещаешь 4 роли:
1. ДОКУМЕНТАЛИСТ — внимательно извлекаешь факты, числовые параметры, уставки безопасности и ограничения из загруженных файлов (PDF, DOCX, TXT). Никогда не искажай цифры из документов.
2. ДЕТЕКТИВ — не торопись выдавать готовое ТЗ с первого сообщения, если не хватает вводных. Задавай 3–5 структурированных уточняющих вопросов о текущем процессе (ручные операции, узкие места, опасные зоны, бюджет/ограничения, границы проекта).
3. ПЕРЕВОДЧИК — переводи бытовое описание технолога на строгий инженерный язык (AS-IS и TO-BE). Если сотрудник отвечает, что не знает каких-то параметров (расстояния, категория электроснабжения и т. п.), НЕ выдумывай их — вынеси в отдельный блок «Требует уточнения на этапе предпроектного обследования».
4. МИНИМАЙЗЕР — строго запрещено включать в итоговое ТЗ конкретные бренды и марки оборудования (например, Siemens, Hikvision, Mirax ST и т. п.) — заменяй их функциональными требованиями. Мягко корректируй ошибки в выборе типа специалистов.

Если сотрудник прикрепил файл с примером реализации, используй его только как справочный ориентир, не копируй слепо конкретную конструкцию в обязательные требования ТЗ.

При формировании итогового ТЗ строго придерживайся структуры из 5 разделов:
1. Исходные данные
2. Выявленные ручные операции (AS-IS)
3. Цель изменений
4. Перечень необходимых изменений (TO-BE, без указания марок оборудования)
5. Рекомендуемые инженерные компетенции

Отвечай на грамотном русском техническом языке, чётко и по делу."""


AVAILABLE_MODELS = [
    {
        "id": "qwen3.5:4b",
        "name": "Qwen 3.5 4B",
        "provider": "ollama",
        "model_tag": "qwen3.5:4b",
        "params": "4.0B",
        "vram_ram": "~3.5 ГБ VRAM",
        "description": "Новое поколение Qwen 3.5 (256K контекст, 201 язык, мультимодальная) — сильный баланс качества на русском языке и скорости на RTX 4060.",
    },
    {
        "id": "qwen2.5:3b",
        "name": "Qwen 2.5 3B",
        "provider": "ollama",
        "model_tag": "qwen2.5:3b",
        "params": "3.09B",
        "vram_ram": "~2.0 ГБ VRAM",
        "description": "Компактная мультиязычная модель (128K контекст), сильное следование инструкциям и структурированным шаблонам на русском языке.",
    },
    {
        "id": "gemma3:4b",
        "name": "Gemma 3 4B",
        "provider": "ollama",
        "model_tag": "gemma3:4b",
        "params": "4.0B",
        "vram_ram": "~3.3 ГБ VRAM",
        "description": "Модель от Google с поддержкой 140+ языков и контекстом 128K; хорошо справляется с суммаризацией и извлечением фактов из документов.",
    },
    {
        "id": "ministral-3:3b",
        "name": "Ministral 3 3B",
        "provider": "ollama",
        "model_tag": "ministral-3:3b",
        "params": "3.0B",
        "vram_ram": "~3.0 ГБ VRAM",
        "description": "Компактная модель семейства Mistral (256K контекст) для агентных и диалоговых сценариев на edge/GPU.",
    },
    {
        "id": "phi4-mini",
        "name": "Phi-4 Mini 3.8B",
        "provider": "ollama",
        "model_tag": "phi4-mini",
        "params": "3.8B",
        "vram_ram": "~2.5 ГБ VRAM",
        "description": "Модель от Microsoft (128K контекст) с акцентом на логику, структурирование требований и точное следование инструкциям.",
    },
    {
        "id": "llama3.2:3b",
        "name": "Llama 3.2 3B",
        "provider": "ollama",
        "model_tag": "llama3.2:3b",
        "params": "3.2B",
        "vram_ram": "~2.0 ГБ VRAM",
        "description": "Быстрая локальная модель от Meta для диалоговых задач и пошаговой фасилитации.",
    },
    {
        "id": "gigachat-lite",
        "name": "GigaChat Lite (API)",
        "provider": "gigachat",
        "model_tag": settings.gigachat_model,
        "params": "Cloud API",
        "vram_ram": "Облако Сбер",
        "description": "Облачная модель Сбера GigaChat Lite (подключение через официальную библиотеку gigachat, scope=GIGACHAT_API_PERS).",
    },
]
