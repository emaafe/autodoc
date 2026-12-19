
from analyzer.java_extractor import (
    extract_methods_from_source,
    extract_classes_from_source,
    parse_javadoc,
)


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
