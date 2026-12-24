# AGENTS.md — Harness Engineering & Trust Pyramid Rules

Mọi AI Agent (Antigravity, Claude Code, Codex, Copilot, OpenCode...) làm việc trong workspace này **BẮT BUỘC** tuân thủ các quy tắc dưới đây trước khi viết hoặc sửa bất kỳ dòng code nào.

## 1. Bắt buộc đọc trước mọi tác vụ
- Đọc `.agent/skills/poteto-mode/SKILL.md` trước khi thực hiện bất kỳ task nào.
- Nếu chạy trên Antigravity IDE, đọc thêm `.agent/skills/poteto-mode/references/agy-tools.md`.
- Nếu tác vụ liên quan đến kiểm chứng hành vi thật, đọc `.agent/skills/principle-prove-it-works/SKILL.md`.

## 2. Quy trình thiết kế & dọn dẹp bắt buộc
1. **Thiết kế ranh giới module & kiểu dữ liệu trước khi code**:
   - Đọc `.agent/skills/architect/SKILL.md` và `.agent/skills/principle-boundary-discipline/SKILL.md`.
   - Xác định rõ data shape, contract ở ranh giới module và ownership trước khi viết implementation.
2. **Xóa trước khi thêm (`Subtract Before You Add`)**:
   - Đọc `.agent/skills/principle-subtract-before-you-add/SKILL.md`.
   - Loại bỏ code thừa, API cũ, biến/hàm chết trước khi thêm logic mới. Không giữ lại "compatibility shim" tạm bợ.
3. **Sửa tận gốc (`Fix Root Causes`)**:
   - Đọc `.agent/skills/principle-fix-root-causes/SKILL.md`.
   - Cấm vá chắp vá triệu chứng; phải truy về nguyên nhân gốc và sửa tại đó.

## 3. Cấm tuyệt đối đường tắt & tắt cảnh báo
Tuyệt đối **KHÔNG** đưa vào codebase các mẫu sau:
- TypeScript / JavaScript: `@ts-ignore`, `@ts-nocheck`, `@ts-expect-error`, `eslint-disable`
- Python: `# type: ignore`, `# noqa`, `# pylint: disable`
- Go: `// nolint`, `//nolint`
- Rust: `#[allow(`
- Ghi chú vá tạm: `HACK:`, `WORKAROUND:`

## 4. Rào cản kỹ thuật cứng & Nghiệm thu (Trust Pyramid)
- Trước khi báo hoàn thành, **BẮT BUỘC** chạy:
  ```bash
  bash .agent/scripts/verify-harness.sh
  ```
- Không được báo "xong" nếu chỉ suy đoán hoặc chỉ thấy "compiles". Phải đính kèm output thực tế từ `.agent/scripts/verify-harness.sh` và bài test kiểm chứng hành vi thật.
