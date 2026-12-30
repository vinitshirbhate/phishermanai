from fastapi import HTTPException


MIB = 1024 * 1024


class RequestLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        received = 0

        async def bounded_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > 51 * MIB:
                raise HTTPException(413, "Request exceeds the 51 MiB limit.")
            return message

        await self.app(scope, bounded_receive, send)
