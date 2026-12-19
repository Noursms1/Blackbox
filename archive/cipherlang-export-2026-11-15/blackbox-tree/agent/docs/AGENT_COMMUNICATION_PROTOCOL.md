# AGENT_COMMUNICATION_PROTOCOL
Envelope: {request_id, correlation_id, sender, recipient, task_id, project_id, permissions, scope, ts}
Every hop authenticated + audit-logged. No privilege inheritance.
