import type { ReactNode } from "react";

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-12 px-6 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-[8px] border border-[#E3E3DE] bg-[#F7F7F5] text-[#52525B]">
        {icon}
      </div>
      <h3 className="text-[14px] font-semibold text-[#18181B]">{title}</h3>
      <p className="mt-1 max-w-sm text-[13px] text-[#71717A] leading-5">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
