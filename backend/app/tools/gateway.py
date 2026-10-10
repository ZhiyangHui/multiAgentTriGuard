from backend.app.security.authorization.policy import ToolRequest, authorize


class ToolGateway:
    """把参数校验、授权和隔离执行集中到一个调用入口。

    Centralize argument validation, authorization, and sandbox execution.
    """

    def __init__(self, sandbox):
        """注入隔离后端，让测试可以验证拒绝时不会执行工具。

        Inject the sandbox so tests can verify denied calls never execute.
        """
        self.sandbox = sandbox

    def invoke(self, role: str, arguments: dict) -> dict:
        """先校验再授权，只有两步通过后才把请求交给沙箱。

        Validate and authorize before handing the request to the sandbox.
        """
        request = ToolRequest.model_validate(arguments)
        authorize(role, request)
        return self.sandbox.execute(request)
