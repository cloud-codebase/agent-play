# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from dataclasses import dataclass
from os import getenv

from dotenv import load_dotenv


@dataclass
class Config:
    project_id: str | None
    port: int
    product_documentation_serving_config: str
    customer_documentation_serving_config: str


def load_config() -> Config:
    load_dotenv()
    return Config(
        port=int(getenv("PORT", "8080")),
        product_documentation_serving_config=getenv(
            "PRODUCT_DOCUMENTATION_SERVING_CONFIG", ""
        ),
        customer_documentation_serving_config=getenv(
            "CUSTOMER_DOCUMENTATION_SERVING_CONFIG", ""
        ),
        project_id=getenv("PROJECT_ID") or None,
    )


config = load_config()
