# Design System — CiteFAQ v2

## 1. Visual Direction
**Quiet Precision / Editorial Support Workbench.**
Maintains the base warm alabaster (`#F7F7F5`) canvas, crisp white surfaces, hairline `#E3E3DE` dividers, and deep spruce-teal (`#0F5C5C`) accent. Expands cleanly to support multi-tenant navigation without visual bloat, gradients, glassmorphism, or generic AI chrome.

## 2. Core Tokens
- **Canvas**: `#F7F7F5` | **Surface**: `#FFFFFF` | **Subtle**: `#F0F0EC` / `#FAFAF8`
- **Hairline Border**: `#E3E3DE` | **Strong Border**: `#CCCCCA`
- **Ink Primary**: `#18181B` | **Secondary**: `#52525B` | **Muted**: `#71717A`
- **Accent (Spruce)**: `#0F5C5C` | **Hover**: `#0B4747` | **Soft Tint**: `#EAF3F3`
- **Semantic States**:
  - Verified / Published / Positive: `#166534` on `#ECFDF3` (`#BBF7D0` border)
  - Pending Review / Fallback / Caution: `#92400E` on `#FEF3C7` (`#FDE68A` border)
  - Clarification / Info: `#1E40AF` on `#EFF6FF` (`#BFDBFE` border)
  - Contradiction / Injection Risk / Danger / Negative: `#991B1B` on `#FEF2F2` (`#FECACA` border)

## 3. Typography & Hierarchy
- UI: `Inter` | Mono: `JetBrains Mono` (`tabular-nums` on every metric, score, latency, timestamp, and quota count).
- Clear 4-level scale: Page title (`17px/600`), Section header (`14.5px/600`), Body/cells (`13px–13.5px/400`), Micro meta/labels (`11px–12px/500`).

## 4. Navigation Structure (Grouped Sidebar)
- **Workspace selector** at top of sidebar (`bot` switcher where relevant).
- **CORE**: `Overview`, `Chatbots`, `Knowledge` (FAQs / Sources / Review Queue), `Playground`
- **INSIGHTS & SUPPORT**: `Analytics`, `Support Queue` (Handoffs)
- **PLATFORM**: `Developers` (API Keys / Webhooks / Integration), `Organization` (Members / Usage / Audit Logs / Settings)
- Bottom bar: API/PostgreSQL health indicator, signed-in user role pill, Sign out button.

## 5. Component Standards
- Crisp `6px` radius inputs/buttons/badges, `8px` panels/tables, `10px` modals/widget.
- Every async screen implements loading skeleton, intentional empty state, error banner + retry, and success toast.
- Accessible keyboard navigation (`Enter`, `Escape`, explicit `aria-label`s, `focus-visible` outlines).
- Widget supports `light`, `dark`, and `auto` themes plus 4 font presets (`inter`, `system`, `serif`, `mono`), isolated cleanly inside open Shadow DOM.
