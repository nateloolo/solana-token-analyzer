"""
AWS Lambda entrypoint.

Wraps the FastAPI app with Mangum so it runs behind a Lambda Function URL
(or API Gateway HTTP API — both use the same v2.0 event format).
"""

from mangum import Mangum

from app.main import app

handler = Mangum(app, lifespan="off")
