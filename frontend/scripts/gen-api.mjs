// Типы API из OpenAPI приложения. Сервер запускать не нужно.
import { execFileSync } from "node:child_process";
import { existsSync, writeFileSync } from "node:fs";
import path from "node:path";
import openapiTS, { astToString } from "openapi-typescript";

const root = path.resolve(import.meta.dirname, "..", "..");
const venv = path.join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const python = process.env.PYTHON || (existsSync(venv) ? venv : "python");

const schema = execFileSync(
  python,
  ["-c", "import json; from app.api import app; print(json.dumps(app.openapi()))"],
  { cwd: root, encoding: "utf-8" },
);
const types = astToString(await openapiTS(JSON.parse(schema)));
const header = "// Сгенерировано `npm run gen:api`. Не редактировать вручную.\n\n";
writeFileSync(path.join(import.meta.dirname, "..", "src", "api", "schema.d.ts"), header + types);
