
import pytest

from analyzer.java_extractor import (
    extract_methods_from_source,
    extract_classes_from_source,
    parse_javadoc,
)


# =========================================================
# PRUEBAS EXISTENTES
# =========================================================


def test_original_method_extraction():
    source = """
public class TestService {

    /**
     * Retorna el doble del valor recibido.
     *
     * @param a valor de entrada
     * @return el doble del valor ingresado
     */
    public int doubleValue(int a) {
        return a * 2;
    }
}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 1

    method = methods[0].to_dict()

    assert method["method_name"] == "doubleValue"
    assert method["signature"] == "public int doubleValue(int a)"
    assert method["return_type"] == "int"
    assert method["parameters"][0]["name"] == "a"
    assert method["javadoc"]["exists"]
    assert method["javadoc"]["return"] == "el doble del valor ingresado"


def test_original_extraction_excludes_constructors():
    source = """
class TestService {

    public TestService() {
    }

    public void execute() {
    }
}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 1
    assert methods[0].method_name == "execute"


def test_documented_class_extraction():
    source = """
package com.example;

/**
 * Servicio de prueba.
 *
 * @author Autor de Prueba
 */
public class TestService {

    /**
     * Ejecuta una operacion.
     */
    public void execute() {
    }
}
"""

    classes = extract_classes_from_source(source)

    assert len(classes) == 1

    documented_class = classes[0]

    assert documented_class.name == "TestService"
    assert documented_class.qualified_name == "com.example.TestService"
    assert documented_class.package_name == "com.example"
    assert documented_class.visibility == "public"
    assert documented_class.description == "Servicio de prueba."
    assert documented_class.declared_author == "Autor de Prueba"

    assert len(documented_class.methods) == 1
    assert documented_class.methods[0].javadoc["exists"]


def test_interfaces_constructors_and_nested_classes():
    source = """
package com.example;

interface Service {
    void execute();
}

public class TestService implements Service {

    public TestService() {
    }

    public void execute() {
        validate();
    }

    private void validate() {
    }

    class Inner {
    }
}
"""

    classes = extract_classes_from_source(source)

    indexed = {
        item.qualified_name: item
        for item in classes
    }

    interface = indexed["com.example.Service"]
    service = indexed["com.example.TestService"]
    inner = indexed["com.example.TestService.Inner"]

    assert len(classes) == 3
    assert interface.kind == "interface"
    assert not interface.methods[0].has_body
    assert interface.methods[0].visibility == "public"

    assert service.implements == ["Service"]
    assert service.methods[0].kind == "constructor"
    assert service.methods[1].references[0].name == "validate"

    assert inner.kind == "class"


def test_declared_exceptions_and_varargs():
    source = """
class Example {

    public void execute(String... values)
        throws IllegalArgumentException {
    }
}
"""

    method = extract_classes_from_source(source)[0].methods[0]

    assert method.parameters[0]["type"] == "String..."
    assert method.declared_exceptions == [
        "IllegalArgumentException"
    ]


def test_javadoc_custom_tags():
    raw = """
/**
 * Procesa una solicitud.
 *
 * @param id identificador
 * @return resultado
 * @example execute(10);
 * @ticket CRQ-12345
 * @notes Nota documental
 * @since 1.0.0
 */
"""

    javadoc = parse_javadoc(raw).to_dict()

    assert javadoc["exists"]
    assert javadoc["description"] == "Procesa una solicitud."
    assert javadoc["params"][0]["name"] == "id"
    assert javadoc["return"] == "resultado"
    assert javadoc["example"] == "execute(10);"
    assert javadoc["ticket"] == "CRQ-12345"
    assert javadoc["notes"] == "Nota documental"
    assert javadoc["since"] == "1.0.0"


def test_missing_javadoc():
    javadoc = parse_javadoc(None).to_dict()

    assert not javadoc["exists"]
    assert javadoc["description"] == ""


# =========================================================
# ANOTACIONES SPRING
# =========================================================


def test_get_mapping_with_path_variable():
    source = """
public class CustomerController {

    /**
     * Delega la busqueda de un cliente al servicio.
     *
     * @param id identificador
     * @return cliente encontrado
     */
    @GetMapping("/{id}")
    public CustomerDTO find(@PathVariable Long id) {
        return customerService.findById(id);
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert method.method_name == "find"
    assert '@GetMapping("/{id}")' in method.method_body
    assert "public CustomerDTO find" in method.method_body
    assert "return customerService.findById(id);" in method.method_body

    assert method.line_end > method.line_start
    assert method.method_body.strip().endswith("}")
    assert method.javadoc.exists


def test_delete_mapping_with_path_variable():
    source = """
public class CustomerController {

    /**
     * Solicita la desactivacion de un cliente.
     *
     * @param id identificador
     */
    @DeleteMapping("/{id}/deactivate")
    public void deactivate(@PathVariable Long id) {
        customerService.deactivate(id);
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert method.method_name == "deactivate"
    assert '@DeleteMapping("/{id}/deactivate")' in method.method_body
    assert "public void deactivate" in method.method_body
    assert "customerService.deactivate(id);" in method.method_body
    assert method.javadoc.exists


def test_multiple_annotations():
    source = """
class Example {

    /**
     * Ejecuta una operacion.
     */
    @Override
    @Transactional
    public void execute() {
        process();
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert "@Override" in method.method_body
    assert "@Transactional" in method.method_body
    assert "process();" in method.method_body
    assert method.javadoc.exists


def test_multiline_annotation():
    source = """
class Example {

    /**
     * Ejecuta una operacion.
     */
    @RequestMapping(
        value = "/{id}",
        method = RequestMethod.GET
    )
    public void execute() {
        process();
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert "@RequestMapping(" in method.method_body
    assert 'value = "/{id}"' in method.method_body
    assert "process();" in method.method_body
    assert method.javadoc.exists


def test_annotation_with_array():
    source = """
class Example {

    /**
     * Ejecuta una operacion.
     */
    @SuppressWarnings({"unchecked", "rawtypes"})
    public void execute() {
        process();
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert '@SuppressWarnings({"unchecked", "rawtypes"})' in method.method_body
    assert "process();" in method.method_body
    assert method.javadoc.exists


# =========================================================
# LLAVES DENTRO DE CADENAS
# =========================================================


@pytest.mark.parametrize("literal", [
    "{",
    "}",
    "{}",
    "{value}",
    "{{",
    "}}",
])
def test_braces_inside_strings(literal):
    source = f"""
class Example {{

    public String execute() {{
        String value = "{literal}";
        return value;
    }}

    public void anotherMethod() {{
    }}
}}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 2

    method = methods[0]

    assert f'String value = "{literal}";' in method.method_body
    assert "return value;" in method.method_body
    assert "anotherMethod" not in method.method_body


@pytest.mark.parametrize("literal", ["{", "}"])
def test_braces_inside_characters(literal):
    source = f"""
class Example {{

    public char execute() {{
        char value = '{literal}';
        return value;
    }}
}}
"""

    method = extract_methods_from_source(source)[0]

    assert f"char value = '{literal}';" in method.method_body
    assert "return value;" in method.method_body


# =========================================================
# LLAVES DENTRO DE COMENTARIOS
# =========================================================


def test_braces_inside_line_comment():
    source = """
class Example {

    public int execute() {
        // Example: }
        int value = 10;
        return value;
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert "// Example: }" in method.method_body
    assert "return value;" in method.method_body


def test_braces_inside_block_comment():
    source = """
class Example {

    public int execute() {
        /*
         * Example: {
         * Another example: }
         * Unbalanced brace: {
         */
        int value = 10;
        return value;
    }

    public void anotherMethod() {
    }
}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 2

    assert "return value;" in methods[0].method_body
    assert "anotherMethod" not in methods[0].method_body


# =========================================================
# ESTRUCTURA DE METODOS
# =========================================================


def test_nested_blocks():
    source = """
class Example {

    public int execute(int value) {
        if (value > 0) {
            for (int i = 0; i < value; i++) {
                value--;
            }
        }
        return value;
    }

    public void anotherMethod() {
    }
}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 2

    method = methods[0]

    assert "value--;" in method.method_body
    assert "return value;" in method.method_body
    assert "anotherMethod" not in method.method_body


def test_multiline_method_signature():
    source = """
class Example {

    /**
     * Suma dos numeros.
     *
     * @param a primer numero
     * @param b segundo numero
     * @return suma
     */
    public int execute(
        int a,
        int b
    ) {
        return a + b;
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert "public int execute(" in method.method_body
    assert "int a," in method.method_body
    assert "int b" in method.method_body
    assert "return a + b;" in method.method_body
    assert method.javadoc.exists


def test_parameter_annotation_with_array():
    source = """
class Example {

    public void execute(
        @ExampleAnnotation({"first", "second"}) String value
    ) {
        process(value);
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert '@ExampleAnnotation({"first", "second"})' in method.method_body
    assert "process(value);" in method.method_body


def test_empty_method():
    source = """
class Example {

    public void execute() {
    }

    public void anotherMethod() {
    }
}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 2
    assert "anotherMethod" not in methods[0].method_body
    assert methods[0].method_body.strip().endswith("}")


def test_single_line_method():
    source = """
class Example {

    public int execute() { return 10; }
}
"""

    method = extract_methods_from_source(source)[0]

    assert method.line_start == method.line_end
    assert "return 10;" in method.method_body


def test_method_line_positions():
    source = """class Example {
    @GetMapping("/{id}")
    public int execute() {
        return 10;
    }
}"""

    method = extract_methods_from_source(source)[0]

    assert method.line_start == 2
    assert method.line_end == 5

    assert method.method_body == (
        '    @GetMapping("/{id}")\n'
        '    public int execute() {\n'
        '        return 10;\n'
        '    }'
    )


# =========================================================
# ASOCIACION DE JAVADOC
# =========================================================


def test_javadoc_with_multiline_annotation():
    source = """
class Example {

    /**
     * Retorna un valor.
     *
     * @return valor constante
     */
    @RequestMapping(
        value = "/{id}",
        method = RequestMethod.GET
    )
    public int execute() {
        return 10;
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert method.javadoc.exists
    assert method.javadoc.description == "Retorna un valor."
    assert method.javadoc.return_value == "valor constante"


def test_javadoc_not_inherited_from_previous_method():
    source = """
class Example {

    /**
     * Primer metodo.
     */
    public void first() {
    }

    @Override
    public void second() {
    }
}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 2

    assert methods[0].javadoc.exists
    assert not methods[1].javadoc.exists
