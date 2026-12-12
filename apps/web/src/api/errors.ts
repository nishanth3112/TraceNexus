// Non-2xx responses: {"error": {"code", "message"}} (docs/api_contracts.md, section 1).
export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}
