# Architecture Design - AI Internal Assistant (Backend)

## 1. Overview
Hệ thống trợ lý AI nội bộ xử lý ticket vận hành với:
- Agentic Chat (tool-calling)
- Workflow có trạng thái (state) + resume
- Approval gate
- RBAC
- Data giả định (seed)

**Stack hiện tại:**
- FastAPI
- LangGraph + LangChain
- PostgreSQL (Supabase) / SQLite (local)
- OpenAI API

## 2. Roles & RBAC
| Role     | Quyền chính |
|----------|-------------|
| Sender   | Tạo ticket, chỉ xem ticket của mình |
| Support  | Xử lý ticket được gán, bổ sung thông tin, lập kế hoạch |
| Approver | Duyệt/Từ chối PendingApproval |
| Admin    | Toàn quyền + quản lý user |

## 3. Workflow States

New → Triage → NeedInfo / Planned → PendingApproval → Executed / Rejected → Closed


## 4. Chat Tools (đã triển khai)
- `tool_read_policy`
- `tool_create_ticket`
- `tool_update_ticket_info`
- `tool_draft_action`
- `tool_get_ticket_status`
- `tool_get_my_assignments`
- `tool_confirm_execution`
- `tool_approve_ticket`
- `tool_get_workflow_knowledge`

## 5. Database
- PostgreSQL (production/demo trên Supabase)
- SQLite (local development)
- Seed data phục vụ demo

## 6. Deployment Target
- Frontend: Vercel
- Backend: Render
- Database: Supabase

