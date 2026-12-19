
from __future__ import annotations

import json
import os
import traceback

from pathlib import Path

from analyzer.changed_files import get_analyzable_files
from analyzer.java_extractor import extract_methods_from_file
from analyzer.normalizer import normalize_methods
from analyzer.rules import evaluate_method
from analyzer.ai_evaluator import evaluate_with_ai
from analyzer.decision_engine import decide
from analyzer.pr_commenter import post_comment

from analyzer.documentation_builder import (
    build_project_documentation,
)

from analyzer.documentation_policy_loader import (
    load_documentation_policy,
    get_format_policy,
)

from analyzer.report_generator import generate_pdf
from analyzer.html_generator import generate_html


# =========================================================
# CONFIGURACION
# =========================================================


_REPORT_PATH = Path("reports/output.json")

_PDF_PATH = Path("reports/output.pdf")

_HTML_PATH = Path("docs/index.html")

_CUSTOM_DOCUMENTATION_POLICY = Path(
    ".github/autodoc/documentation-policy.yaml"
)


# =========================================================
# VALIDACION DOCUMENTAL
# =========================================================


def run_validation() -> None:

    files = get_analyzable_files()

    all_results = []

    for file in files:

        extracted = extract_methods_from_file(file)

        normalized = normalize_methods(extracted)

        for method in normalized:

            rules_eval = evaluate_method(method)

            # Ejecutar IA solo si corresponde

            if (
                rules_eval["status"] != "FAIL"
                and not rules_eval.get("exempted", False)
            ):

                ai_eval = evaluate_with_ai(method)

            else:

                ai_eval = None

            final = decide(rules_eval, ai_eval)

            all_results.append({
                "file": file,
                "method": method,
                "final_status": final["final_status"],
                "details": final
            })

    # Crear carpeta de reportes

    _REPORT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # Guardar JSON de validacion

    with _REPORT_PATH.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            all_results,
            file,
            indent=2
        )

    print("=== AutoDoc Results ===")

    print(json.dumps(
        all_results,
        indent=2
    ))

    # Publicar comentario en PR

    post_comment()


# =========================================================
# RESULTADOS DE GENERACION DOCUMENTAL
# =========================================================


def _publish_documentation_outputs(
    results: dict[str, str]
) -> None:

    output_file = os.getenv("GITHUB_OUTPUT")

    if not output_file:
        return

    with open(
        output_file,
        "a",
        encoding="utf-8"
    ) as file:

        for key, value in results.items():

            file.write(f"{key}={value}\n")


# =========================================================
# GENERACION DOCUMENTAL
# =========================================================


def run_documentation() -> dict[str, str]:

    results = {
        "pdf_status": "skipped",
        "html_status": "skipped",
    }

    print("=== AutoDoc Documentation Generation ===")

    # Cargar politica documental

    try:

        custom_policy_path = (
            _CUSTOM_DOCUMENTATION_POLICY
            if _CUSTOM_DOCUMENTATION_POLICY.exists()
            else None
        )

        policy = load_documentation_policy(
            custom_policy_path
        )

        pdf_config = get_format_policy(
            policy,
            "pdf"
        )

        html_config = get_format_policy(
            policy,
            "html"
        )

    except Exception as error:

        print(
            f"ERROR: Could not load documentation policy: {error}"
        )

        traceback.print_exc()

        results["pdf_status"] = "failed"
        results["html_status"] = "failed"

        return results

    # No construir el modelo si ambos formatos
    # se encuentran deshabilitados

    if (
        not pdf_config["enabled"]
        and not html_config["enabled"]
    ):

        print("Documentation generation disabled.")

        return results

    # Construir el modelo documental una sola vez

    try:

        documentation = build_project_documentation(
            project_root="."
        )

    except Exception as error:

        print(
            f"ERROR: Could not build documentation model: {error}"
        )

        traceback.print_exc()

        if pdf_config["enabled"]:
            results["pdf_status"] = "failed"

        if html_config["enabled"]:
            results["html_status"] = "failed"

        return results

    # Generar PDF

    if pdf_config["enabled"]:

        try:

            output = generate_pdf(
                documentation,
                policy=policy,
                output_path=_PDF_PATH
            )

            if output is None or not output.is_file():

                raise RuntimeError(
                    "PDF output was not generated"
                )

            results["pdf_status"] = "generated"

        except Exception as error:

            print(
                f"ERROR: PDF generation failed: {error}"
            )

            traceback.print_exc()

            results["pdf_status"] = "failed"

    # Generar HTML

    if html_config["enabled"]:

        try:

            output = generate_html(
                documentation,
                policy=policy,
                output_path=_HTML_PATH
            )

            if output is None or not output.is_file():

                raise RuntimeError(
                    "HTML output was not generated"
                )

            results["html_status"] = "generated"

        except Exception as error:

            print(
                f"ERROR: HTML generation failed: {error}"
            )

            traceback.print_exc()

            results["html_status"] = "failed"

    print("=== Documentation Generation Results ===")

    print(json.dumps(
        results,
        indent=2
    ))

    return results


# =========================================================
# ORQUESTADOR PRINCIPAL
# =========================================================


def main() -> None:

    run_validation()

    documentation_results = run_documentation()

    _publish_documentation_outputs(
        documentation_results
    )


if __name__ == "__main__":
    main()
