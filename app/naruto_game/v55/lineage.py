from __future__ import annotations

import hashlib
import random

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.naruto_game.models import NinjaProfile
from app.naruto_game.v55_models import NinjaLineageV55

TRAITS = {
    "uchiha": ["острое зрение", "эмоциональная память", "склонность к огненным техникам"],
    "hyuga": ["точный контроль чакры", "наблюдательность", "дисциплина тайдзюцу"],
    "uzumaki": ["сильная жизненная энергия", "талант к печатям", "упорство"],
    "senju": ["универсальность", "сильная воля", "выносливость"],
    "nara": ["тактическое мышление", "терпение", "контроль теней"],
}

LATENT_BY_BLOODLINE = {
    "uchiha": ["необычный рисунок чакры глаз", "редкая совместимость с гендзюцу"],
    "hyuga": ["расширенная сенсорная зона", "особая точность тенкецу"],
    "uzumaki": ["аномальная устойчивость печатей", "цепи чакры: латентный потенциал"],
    "senju": ["необычная жизненная энергия", "след древесной совместимости"],
    "nara": ["усиленная пространственная память", "редкая пластичность теневой чакры"],
}
GENERIC_LATENT = ["редкий контроль чакры", "необычная совместимость стихий", "усиленная сенсорика"]


class LineageService:
    async def ensure(self, session: AsyncSession, profile: NinjaProfile) -> NinjaLineageV55:
        row = await session.scalar(select(NinjaLineageV55).where(NinjaLineageV55.user_id == profile.user_id))
        if row:
            # Legacy is progression/context, not a direct combat multiplier.
            row.legacy_points = max(int(row.legacy_points or 0), int(profile.level) + int(profile.missions_completed) // 5)
            return row
        bloodline = (profile.bloodline or "none").casefold()
        seed = int(hashlib.sha1(f"lineage:{profile.user_id}:{bloodline}".encode()).hexdigest()[:12], 16)
        rng = random.Random(seed)
        choices = TRAITS.get(bloodline, ["быстрая обучаемость", "стойкость", "наблюдательность"])
        inherited = rng.sample(choices, k=min(2, len(choices)))
        latent = None
        # Rare and narrative-only by design: this does not add raw damage/HP and
        # therefore cannot become a pay-to-win shortcut.
        if rng.random() < 0.08:
            latent = rng.choice(LATENT_BY_BLOODLINE.get(bloodline, GENERIC_LATENT))
        ancestors = [
            {
                "name": rng.choice(["Акира", "Рэн", "Сора", "Мэй", "Хару", "Каэдэ"]),
                "era": "прошлая эпоха",
                "bloodline": bloodline,
                "legacy": rng.choice(["разведчик", "медик", "защитник деревни", "мастер печатей", "странствующий шиноби"]),
            },
            {
                "name": rng.choice(["Иори", "Нао", "Шин", "Юна", "Рику", "Асука"]),
                "era": "эпоха до основания деревень",
                "bloodline": bloodline,
                "legacy": rng.choice(["хранитель свитков", "следопыт", "тактик", "ремесленник", "сенсор"]),
            },
        ]
        row = NinjaLineageV55(
            user_id=profile.user_id,
            dynasty_name=f"Ветвь {profile.name}",
            ancestors=ancestors,
            inherited_traits=inherited,
            latent_gene=latent,
            legacy_points=int(profile.level) + int(profile.missions_completed) // 5,
        )
        session.add(row)
        await session.flush()
        return row

    @staticmethod
    def tree_text(row: NinjaLineageV55) -> str:
        lines = []
        for ancestor in row.ancestors or []:
            lines.append(
                f"• {ancestor.get('name', 'Неизвестный')} — {ancestor.get('era', 'эпоха неизвестна')}; "
                f"{ancestor.get('legacy', 'след утрачен')}"
            )
        return "\n".join(lines) or "• Архив рода пока пуст"


lineage_service = LineageService()
