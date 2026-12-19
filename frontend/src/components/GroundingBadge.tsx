export function GroundingBadge({ ok }: { ok: boolean }) {
  return ok ? (
    <span title="Цитата найдена в указанном пункте" className="rounded-md bg-good-bg px-1.5 py-0.5 text-[11px] whitespace-nowrap text-good">
      ✓ подтверждено
    </span>
  ) : (
    <span
      title="Цитаты нет в указанном пункте — возможная галлюцинация модели"
      className="rounded-md bg-bad-bg px-1.5 py-0.5 text-[11px] whitespace-nowrap text-bad"
    >
      ⚠ не подтверждено
    </span>
  );
}
