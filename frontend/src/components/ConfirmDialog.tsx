import { X } from "lucide-react";

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Delete",
  loading = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#18181B]/35 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-dialog-title"
    >
      <div className="w-full max-w-md rounded-[10px] border border-[#E3E3DE] bg-white shadow-[0_12px_32px_rgba(24,24,27,0.14)]">
        <div className="flex items-start justify-between border-b border-[#E3E3DE] px-5 py-4">
          <h2 id="confirm-dialog-title" className="text-[15px] font-semibold text-[#18181B]">
            {title}
          </h2>
          <button
            type="button"
            onClick={onCancel}
            className="text-[#71717A] hover:text-[#18181B] cursor-pointer"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="px-5 py-4 text-[13.5px] leading-5 text-[#52525B]">{description}</div>
        <div className="flex items-center justify-end gap-2 border-t border-[#E3E3DE] bg-[#FAFAF8] px-5 py-3 rounded-b-[10px]">
          <button
            type="button"
            onClick={onCancel}
            disabled={loading}
            className="h-8 rounded-[6px] border border-[#E3E3DE] bg-white px-3 text-[13px] font-medium text-[#18181B] hover:bg-[#F0F0EC] cursor-pointer disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={loading}
            className="h-8 rounded-[6px] bg-[#991B1B] px-3 text-[13px] font-medium text-white hover:bg-[#7F1D1D] cursor-pointer disabled:opacity-50"
          >
            {loading ? "Deleting..." : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
