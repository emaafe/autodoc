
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


# =========================================================
# HELPERS PARA REFERENCIAS
# =========================================================


def get_documented_class(source, name="Example"):
    return next(
        item
        for item in extract_classes_from_source(source)
        if item.name == name
    )


def get_references(source, method_name="execute", class_name="Example"):
    documented_class = get_documented_class(source, class_name)

    method = next(
        item
        for item in documented_class.methods
        if item.name == method_name
    )

    return method.references


# =========================================================
# IMPORTACIONES
# =========================================================


def test_extract_imports():
    source = """
package com.example;

import com.example.service.CustomerService;
import java.util.List;
import java.util.concurrent.*;

class Example {
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.imports == [
        "com.example.service.CustomerService",
        "java.util.List",
        "java.util.concurrent.*",
    ]

    assert documented_class.static_imports == []


def test_extract_static_imports():
    source = """
import static java.lang.Math.max;
import static com.example.Validator.*;

class Example {
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.imports == []

    assert documented_class.static_imports == [
        "java.lang.Math.max",
        "com.example.Validator.*",
    ]


def test_nested_class_imports():
    source = """
import java.util.List;

class Example {
    class Inner {
    }
}
"""

    classes = extract_classes_from_source(source)

    assert classes[0].imports == ["java.util.List"]
    assert classes[1].imports == ["java.util.List"]

    assert classes[0].imports is not classes[1].imports


# =========================================================
# ATRIBUTOS DE CLASE
# =========================================================


def test_extract_class_fields():
    source = """
class Example {

    private CustomerService service;
    private Long id;
    private int count;
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.fields == {
        "service": "CustomerService",
        "id": "Long",
        "count": "int",
    }


def test_extract_generic_fields():
    source = """
class Example {

    private List<Customer> customers;
    private Map<String, Customer> indexed;
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.fields == {
        "customers": "List<Customer>",
        "indexed": "Map<String, Customer>",
    }


def test_extract_array_fields():
    source = """
class Example {

    private String[] names;
    private int values[];
    private Long[][] identifiers;
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.fields == {
        "names": "String[]",
        "values": "int[]",
        "identifiers": "Long[][]",
    }


def test_extract_multiple_field_declarations():
    source = """
class Example {

    private int first, second;
    private String name, names[];
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.fields == {
        "first": "int",
        "second": "int",
        "name": "String",
        "names": "String[]",
    }


def test_nested_class_fields_are_independent():
    source = """
class Example {

    private CustomerService service;

    class Inner {
        private OtherService service;
    }
}
"""

    classes = extract_classes_from_source(source)

    assert classes[0].fields == {
        "service": "CustomerService"
    }

    assert classes[1].fields == {
        "service": "OtherService"
    }


# =========================================================
# TIPOS DE OBJETOS INVOCADOS
# =========================================================


def test_reference_on_class_field():
    source = """
class Example {

    private CustomerService service;

    void execute(Long id) {
        service.find(id);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.name == "find"
    assert reference.qualifier == "service"
    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_count == 1
    assert reference.argument_types == ["Long"]

    assert not reference.resolved
    assert reference.target_id == ""


def test_reference_on_parameter():
    source = """
class Example {

    void execute(CustomerService service, Long id) {
        service.find(id);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_types == ["Long"]


def test_reference_on_local_variable():
    source = """
class Example {

    void execute(Long id) {
        CustomerService service = new CustomerService();
        service.find(id);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_types == ["Long"]


def test_reference_on_generic_field():
    source = """
class Example {

    private Repository<Customer> repository;

    void execute(Customer customer) {
        repository.save(customer);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.qualifier_type == "Repository<Customer>"
    assert reference.argument_types == ["Customer"]


def test_reference_on_explicit_this_field():
    source = """
class Example {

    private CustomerService service;

    void execute(Long id) {
        this.service.find(id);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.name == "find"
    assert reference.qualifier == "this.service"
    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_types == ["Long"]


def test_reference_on_current_class():
    source = """
class Example {

    void execute() {
        validate();
        this.validate();
    }

    void validate() {
    }
}
"""

    references = get_references(source)

    assert len(references) == 2

    assert references[0].qualifier == ""
    assert references[1].qualifier == "this"

    assert all(
        reference.qualifier_kind == "current"
        for reference in references
    )


def test_reference_on_super():
    source = """
class Example extends Parent {

    void execute() {
        super.validate();
    }
}
"""

    reference = get_references(source)[0]

    assert reference.qualifier == "super"
    assert reference.qualifier_kind == "super"


def test_unknown_qualifier():
    source = """
class Example {

    void execute() {
        repository.save();
    }
}
"""

    reference = get_references(source)[0]

    assert reference.qualifier == "repository"
    assert reference.qualifier_type == ""
    assert reference.qualifier_kind == "unknown"


def test_static_class_candidate():
    source = """
import com.example.CustomerValidator;

class Example {

    void execute(Long id) {
        CustomerValidator.validate(id);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.qualifier == "CustomerValidator"
    assert reference.qualifier_kind == "unknown"
    assert reference.argument_types == ["Long"]


# =========================================================
# TIPOS DE ARGUMENTOS
# =========================================================


def test_parameter_argument_types():
    source = """
class Example {

    void execute(Long id, String name, boolean active) {
        save(id, name, active);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_count == 3

    assert reference.argument_types == [
        "Long",
        "String",
        "boolean",
    ]


def test_local_argument_types():
    source = """
class Example {

    void execute() {
        Long id = 10L;
        String name = "Example";
        save(id, name);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == [
        "Long",
        "String",
    ]


def test_field_argument_types():
    source = """
class Example {

    private Long id;
    private Customer customer;

    void execute() {
        save(id, customer);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == [
        "Long",
        "Customer",
    ]


def test_explicit_this_argument():
    source = """
class Example {

    private Long id;

    void execute(String id) {
        save(this.id);
        save(id);
    }
}
"""

    references = get_references(source)

    assert references[0].argument_types == ["Long"]
    assert references[1].argument_types == ["String"]


@pytest.mark.parametrize("literal,expected", [
    ("10", "int"),
    ("10L", "long"),
    ("true", "boolean"),
    ("false", "boolean"),
    ('"Example"', "String"),
    ("'a'", "char"),
    ("1.5", "double"),
    ("1.5f", "float"),
    ("10d", "double"),
    ("1e3", "double"),
    ("0x10", "int"),
    ("0b10", "int"),
    ("0x10L", "long"),
    ("null", ""),
])
def test_literal_argument_types(literal, expected):
    source = f"""
class Example {{

    void execute() {{
        save({literal});
    }}
}}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == [expected]


def test_cast_argument_type():
    source = """
class Example {

    void execute(Object value) {
        save((Customer) value);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == ["Customer"]


def test_new_object_argument_type():
    source = """
class Example {

    void execute() {
        save(new Customer());
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == ["Customer"]


def test_new_array_argument_type():
    source = """
class Example {

    void execute() {
        save(new String[10]);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == ["String[]"]


def test_varargs_argument_type():
    source = """
class Example {

    void execute(String... values) {
        save(values);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == ["String[]"]


def test_unknown_expression_argument():
    source = """
class Example {

    void execute(int a, int b) {
        save(a + b);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == [""]


def test_method_return_argument_remains_unknown():
    source = """
class Example {

    void execute() {
        save(getCustomer());
    }
}
"""

    references = get_references(source)

    assert len(references) == 2
    assert references[0].name == "save"
    assert references[0].argument_types == [""]
    assert references[1].name == "getCustomer"


# =========================================================
# AMBITOS DE VARIABLES
# =========================================================


def test_parameter_shadows_field():
    source = """
class Example {

    private CustomerService service;

    void execute(AlternativeService service) {
        service.find();
    }
}
"""

    reference = get_references(source)[0]

    assert reference.qualifier_type == "AlternativeService"


def test_local_variable_shadows_field():
    source = """
class Example {

    private CustomerService service;

    void execute() {
        AlternativeService service = new AlternativeService();
        service.find();
    }
}
"""

    reference = get_references(source)[0]

    assert reference.qualifier_type == "AlternativeService"


def test_block_scope():
    source = """
class Example {

    private CustomerService service;

    void execute() {
        service.find();

        {
            AlternativeService service = new AlternativeService();
            service.find();
        }

        service.find();
    }
}
"""

    references = get_references(source)

    assert [
        reference.qualifier_type
        for reference in references
    ] == [
        "CustomerService",
        "AlternativeService",
        "CustomerService",
    ]


def test_declaration_order():
    source = """
class Example {

    private CustomerService service;

    void execute() {
        service.find();

        AlternativeService service = new AlternativeService();

        service.find();
    }
}
"""

    references = get_references(source)

    assert references[0].qualifier_type == "CustomerService"
    assert references[1].qualifier_type == "AlternativeService"


def test_if_block_scope():
    source = """
class Example {

    private CustomerService service;

    void execute(boolean condition) {
        if (condition) {
            AlternativeService service = new AlternativeService();
            service.find();
        }

        service.find();
    }
}
"""

    references = get_references(source)

    assert references[0].qualifier_type == "AlternativeService"
    assert references[1].qualifier_type == "CustomerService"


def test_for_scope():
    source = """
class Example {

    private Long value;

    void execute() {
        for (int value = 0; value < 10; value++) {
            save(value);
        }

        save(value);
    }
}
"""

    references = get_references(source)

    assert references[0].argument_types == ["int"]
    assert references[1].argument_types == ["Long"]


def test_enhanced_for_scope():
    source = """
class Example {

    private Long value;

    void execute(List<Customer> customers) {
        for (Customer value : customers) {
            save(value);
        }

        save(value);
    }
}
"""

    references = get_references(source)

    assert references[0].argument_types == ["Customer"]
    assert references[1].argument_types == ["Long"]


def test_catch_scope():
    source = """
class Example {

    private String error;

    void execute() {
        try {
        } catch (IllegalArgumentException error) {
            save(error);
        }

        save(error);
    }
}
"""

    references = get_references(source)

    assert references[0].argument_types == [
        "IllegalArgumentException"
    ]

    assert references[1].argument_types == ["String"]


def test_synchronized_scope():
    source = """
class Example {

    private CustomerService service;

    void execute() {
        synchronized (this) {
            AlternativeService service = new AlternativeService();
            service.find();
        }

        service.find();
    }
}
"""

    references = get_references(source)

    assert references[0].qualifier_type == "AlternativeService"
    assert references[1].qualifier_type == "CustomerService"


def test_lambda_parameter_scope():
    source = """
class Example {

    private String value;

    void execute() {
        Consumer<Customer> consumer = (Customer value) -> save(value);
        save(value);
    }
}
"""

    references = get_references(source)

    assert references[0].argument_types == ["Customer"]
    assert references[1].argument_types == ["String"]


def test_inferred_lambda_parameter_remains_unknown():
    source = """
class Example {

    private String value;

    void execute() {
        Consumer<Customer> consumer = value -> save(value);
        save(value);
    }
}
"""

    references = get_references(source)

    assert references[0].argument_types == [""]
    assert references[1].argument_types == ["String"]


def test_explicit_this_ignores_local_shadowing():
    source = """
class Example {

    private CustomerService service;

    void execute(AlternativeService service) {
        service.find();
        this.service.find();
    }
}
"""

    references = get_references(source)

    assert references[0].qualifier_type == "AlternativeService"
    assert references[1].qualifier_type == "CustomerService"


# =========================================================
# EXPRESIONES Y REFERENCIAS NO RESUELTAS
# =========================================================


def test_chained_invocations():
    source = """
class Example {

    private CustomerService service;

    void execute(Long id) {
        service.find(id).getName();
    }
}
"""

    references = get_references(source)

    assert len(references) == 2

    assert references[0].name == "find"
    assert references[0].qualifier_type == "CustomerService"
    assert references[0].argument_types == ["Long"]

    assert references[1].name == "getName"
    assert references[1].qualifier_kind == "expression"
    assert references[1].qualifier_type == ""


def test_unknown_nested_qualifier():
    source = """
class Example {

    private CustomerService service;

    void execute() {
        service.repository.save();
    }
}
"""

    reference = get_references(source)[0]

    assert reference.qualifier == "service.repository"
    assert reference.qualifier_type == ""
    assert reference.qualifier_kind == "unknown"


def test_anonymous_class_methods_not_attributed_to_outer_method():
    source = """
class Example {

    void execute() {
        Runnable runnable = new Runnable() {
            public void run() {
                internal();
            }
        };

        external();
    }
}
"""

    references = get_references(source)

    assert len(references) == 1
    assert references[0].name == "external"


def test_local_class_methods_not_attributed_to_outer_method():
    source = """
class Example {

    void execute() {
        class Local {
            void run() {
                internal();
            }
        }

        external();
    }
}
"""

    references = get_references(source)

    assert len(references) == 1
    assert references[0].name == "external"


def test_interface_without_body_has_no_references():
    source = """
interface Example {

    Customer find(Long id);
}
"""

    documented_class = get_documented_class(source)

    assert not documented_class.methods[0].has_body
    assert documented_class.methods[0].references == []


# =========================================================
# INDEPENDENCIA DEL FRAMEWORK
# =========================================================


@pytest.mark.parametrize("annotation", [
    "",
    "@Autowired",
    "@Inject",
    "@Resource",
])
def test_framework_independent_field_type(annotation):
    source = f"""
class Example {{

    {annotation}
    private CustomerService service;

    void execute(Long id) {{
        service.find(id);
    }}
}}
"""

    reference = get_references(source)[0]

    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_types == ["Long"]


def test_customer_controller_reference():
    source = """
package com.example.controller;

import com.example.service.CustomerService;
import com.example.dto.CustomerDTO;

@RestController
public class CustomerController {

    private final CustomerService service;

    public CustomerController(CustomerService service) {
        this.service = service;
    }

    @GetMapping("/{id}")
    public CustomerDTO find(@PathVariable Long id) {
        return service.find(id);
    }
}
"""

    documented_class = get_documented_class(
        source,
        "CustomerController"
    )

    assert documented_class.fields == {
        "service": "CustomerService"
    }

    assert documented_class.imports == [
        "com.example.service.CustomerService",
        "com.example.dto.CustomerDTO",
    ]

    method = next(
        item
        for item in documented_class.methods
        if item.name == "find"
    )

    reference = method.references[0]

    assert reference.name == "find"
    assert reference.qualifier == "service"
    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_types == ["Long"]

    assert not reference.resolved
    assert reference.target_id == ""


# =========================================================
# TREE-SITTER - SINTAXIS JAVA MODERNA
# =========================================================


def test_module_declaration():
    source = """
module com.example {
    requires java.sql;
    exports com.example.service;
}
"""

    assert extract_classes_from_source(source) == []
    assert extract_methods_from_source(source) == []


def test_record_extraction():
    source = """
package com.example;

/**
 * Representa un cliente.
 */
public record Customer(Long id, String name) {

    /**
     * Retorna el nombre del cliente.
     */
    public String displayName() {
        return name;
    }
}
"""

    classes = extract_classes_from_source(source)

    assert len(classes) == 1

    documented_class = classes[0]

    assert documented_class.kind == "record"
    assert documented_class.name == "Customer"
    assert documented_class.qualified_name == "com.example.Customer"
    assert documented_class.description == "Representa un cliente."

    assert documented_class.fields == {
        "id": "Long",
        "name": "String",
    }

    assert len(documented_class.methods) == 1

    method = documented_class.methods[0]

    assert method.name == "displayName"
    assert method.return_type == "String"
    assert method.signature == "public String displayName()"
    assert method.has_body
    assert method.javadoc["exists"]

    assert method.id == (
        "<memory>::com.example.Customer"
        "::method:displayName()"
    )


def test_record_does_not_generate_implicit_methods():
    source = """
public record Customer(Long id, String name) {}
"""

    documented_class = extract_classes_from_source(source)[0]

    assert documented_class.kind == "record"
    assert documented_class.methods == []


def test_record_compact_constructor():
    source = """
public record Customer(Long id, String name) {

    public Customer {
        validate(id, name);
    }
}
"""

    documented_class = extract_classes_from_source(source)[0]

    assert len(documented_class.methods) == 1

    constructor = documented_class.methods[0]

    assert constructor.name == "Customer"
    assert constructor.kind == "constructor"
    assert constructor.return_type == ""
    assert constructor.has_body

    assert constructor.parameters == [
        {"name": "id", "type": "Long"},
        {"name": "name", "type": "String"},
    ]

    assert constructor.signature == (
        "public Customer(Long id, String name)"
    )

    assert constructor.id == (
        "<memory>::Customer::constructor:Customer(Long,String)"
    )

    assert len(constructor.references) == 1

    reference = constructor.references[0]

    assert reference.name == "validate"
    assert reference.argument_types == ["Long", "String"]


def test_record_explicit_constructor():
    source = """
public record Customer(Long id, String name) {

    public Customer(Long id, String name) {
        this.id = id;
        this.name = name;
    }
}
"""

    documented_class = extract_classes_from_source(source)[0]

    assert len(documented_class.methods) == 1

    constructor = documented_class.methods[0]

    assert constructor.kind == "constructor"
    assert constructor.name == "Customer"
    assert constructor.has_body

    assert constructor.parameters == [
        {"name": "id", "type": "Long"},
        {"name": "name", "type": "String"},
    ]


def test_record_methods_excluded_from_ai_evaluation():
    source = """
public record Customer(Long id, String name) {

    public Customer {
        validate(id);
    }

    public String displayName() {
        return name;
    }
}

class Service {

    public void execute() {}
}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 1
    assert methods[0].class_name == "Service"
    assert methods[0].method_name == "execute"


def test_sealed_and_non_sealed_classes():
    source = """
public sealed class Parent permits Child, OtherChild {

    public void execute() {}
}

final class Child extends Parent {}

non-sealed class OtherChild extends Parent {}
"""

    classes = {
        item.name: item
        for item in extract_classes_from_source(source)
    }

    assert len(classes) == 3

    assert "sealed" in classes["Parent"].modifiers
    assert "final" in classes["Child"].modifiers
    assert "non-sealed" in classes["OtherChild"].modifiers

    assert classes["Child"].extends == ["Parent"]
    assert classes["OtherChild"].extends == ["Parent"]

    methods = extract_methods_from_source(source)

    assert len(methods) == 1
    assert methods[0].method_name == "execute"


def test_sealed_interface():
    source = """
sealed interface Service permits DefaultService {

    void execute();
}

final class DefaultService implements Service {

    public void execute() {}
}
"""

    classes = {
        item.name: item
        for item in extract_classes_from_source(source)
    }

    service = classes["Service"]

    assert service.kind == "interface"
    assert "sealed" in service.modifiers
    assert not service.methods[0].has_body

    implementation = classes["DefaultService"]

    assert implementation.implements == ["Service"]
    assert implementation.methods[0].has_body


# =========================================================
# TREE-SITTER - SWITCH Y PATTERN MATCHING
# =========================================================


def test_switch_expression():
    source = """
class Example {

    public int execute(int value) {
        return switch (value) {
            case 1 -> 10;
            case 2 -> 20;
            default -> 0;
        };
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert method.method_name == "execute"
    assert "return switch (value)" in method.method_body
    assert "case 1 -> 10;" in method.method_body
    assert "default -> 0;" in method.method_body
    assert method.method_body.strip().endswith("}")


def test_switch_expression_with_references():
    source = """
class Example {

    int execute(int value) {
        return switch (value) {
            case 1 -> first(value);
            default -> second(value);
        };
    }
}
"""

    references = get_references(source)

    assert [
        reference.name
        for reference in references
    ] == [
        "first",
        "second",
    ]

    assert [
        reference.argument_types
        for reference in references
    ] == [
        ["int"],
        ["int"],
    ]


def test_switch_expression_with_yield():
    source = """
class Example {

    int execute(int value) {
        return switch (value) {
            case 1 -> {
                int result = calculate(value);
                yield result;
            }
            default -> 0;
        };
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert "yield result;" in method.method_body

    references = get_references(source)

    assert len(references) == 1
    assert references[0].name == "calculate"
    assert references[0].argument_types == ["int"]


def test_switch_rule_scope():
    source = """
class Example {

    private Long value;

    void execute(int option) {
        switch (option) {
            case 1 -> {
                String value = "Example";
                save(value);
            }
            default -> save(value);
        }

        save(value);
    }
}
"""

    references = get_references(source)

    assert [
        reference.argument_types
        for reference in references
    ] == [
        ["String"],
        ["Long"],
        ["Long"],
    ]


def test_switch_pattern_matching():
    source = """
class Example {

    String execute(Object value) {
        return switch (value) {
            case String text -> format(text);
            case Integer number -> format(number);
            default -> "Unknown";
        };
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert "case String text -> format(text);" in method.method_body
    assert "case Integer number -> format(number);" in method.method_body

    references = get_references(source)

    assert len(references) == 2

    assert [
        reference.name
        for reference in references
    ] == [
        "format",
        "format",
    ]

    # Flow-dependent type resolution is not implemented.
    assert references[0].argument_types == [""]
    assert references[1].argument_types == [""]


def test_instanceof_pattern_matching():
    source = """
class Example {

    void execute(Object value) {
        if (value instanceof String text) {
            save(text);
        }
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert "value instanceof String text" in method.method_body

    references = get_references(source)

    assert len(references) == 1
    assert references[0].name == "save"
    assert references[0].argument_types == [""]


# =========================================================
# TREE-SITTER - TEXT BLOCKS
# =========================================================


def test_text_block_method_extraction():
    source = '''
class Example {

    public String execute() {
        String value = """
            {
                "name": "Example",
                "value": "{id}"
            }
            """;

        return value;
    }

    public void anotherMethod() {}
}
'''

    methods = extract_methods_from_source(source)

    assert len(methods) == 2

    method = methods[0]

    assert method.method_name == "execute"
    assert 'String value = """' in method.method_body
    assert '"value": "{id}"' in method.method_body
    assert "return value;" in method.method_body
    assert "anotherMethod" not in method.method_body


def test_text_block_argument_type():
    source = '''
class Example {

    void execute() {
        save("""
            Example
            """);
    }
}
'''

    references = get_references(source)

    assert len(references) == 1
    assert references[0].name == "save"
    assert references[0].argument_types == ["String"]


# =========================================================
# TREE-SITTER - INFERENCIA DE VARIABLES VAR
# =========================================================


def test_var_object_type_inference():
    source = """
class Example {

    void execute(Long id) {
        var service = new CustomerService();
        service.find(id);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.name == "find"
    assert reference.qualifier == "service"
    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_types == ["Long"]


@pytest.mark.parametrize("initializer,expected", [
    ("10", "int"),
    ("10L", "long"),
    ("true", "boolean"),
    ("false", "boolean"),
    ('"Example"', "String"),
    ("'a'", "char"),
    ("1.5", "double"),
    ("1.5f", "float"),
    ("new Customer()", "Customer"),
    ("new String[10]", "String[]"),
])
def test_var_argument_type_inference(initializer, expected):
    source = f"""
class Example {{

    void execute() {{
        var value = {initializer};
        save(value);
    }}
}}
"""

    references = get_references(source)

    assert len(references) == 1
    assert references[0].name == "save"
    assert references[0].argument_types == [expected]


def test_var_type_inference_from_parameter():
    source = """
class Example {

    void execute(Customer customer) {
        var value = customer;
        save(value);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == ["Customer"]


def test_var_type_inference_from_cast():
    source = """
class Example {

    void execute(Object value) {
        var customer = (Customer) value;
        save(customer);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == ["Customer"]


def test_var_unknown_method_return_type():
    source = """
class Example {

    void execute() {
        var customer = getCustomer();
        save(customer);
    }
}
"""

    references = get_references(source)

    assert len(references) == 2
    assert references[0].name == "getCustomer"
    assert references[1].name == "save"
    assert references[1].argument_types == [""]


def test_var_unknown_expression_type():
    source = """
class Example {

    void execute(int a, int b) {
        var value = a + b;
        save(value);
    }
}
"""

    reference = get_references(source)[0]

    assert reference.argument_types == [""]


def test_var_block_scope():
    source = """
class Example {

    private CustomerService service;

    void execute() {
        service.find();

        {
            var service = new AlternativeService();
            service.find();
        }

        service.find();
    }
}
"""

    references = get_references(source)

    assert [
        reference.qualifier_type
        for reference in references
    ] == [
        "CustomerService",
        "AlternativeService",
        "CustomerService",
    ]


def test_var_enhanced_for_remains_unknown():
    source = """
class Example {

    private String value;

    void execute(List<Customer> customers) {
        for (var value : customers) {
            save(value);
        }

        save(value);
    }
}
"""

    references = get_references(source)

    assert references[0].argument_types == [""]
    assert references[1].argument_types == ["String"]


def test_var_lambda_parameter_remains_unknown():
    source = """
class Example {

    private String value;

    void execute() {
        Consumer<Customer> consumer = (var value) -> save(value);
        save(value);
    }
}
"""

    references = get_references(source)

    assert references[0].argument_types == [""]
    assert references[1].argument_types == ["String"]


# =========================================================
# TREE-SITTER - POSICIONES Y DELIMITACION DEL CST
# =========================================================


def test_unicode_method_extraction():
    source = """class Example {
    // Información anterior al método: áéíóú ñ 日本語
    /**
     * Retorna información del cliente.
     */
    public String descripción() {
        return "Información del cliente";
    }
}"""

    method = extract_methods_from_source(source)[0]

    assert method.method_name == "descripción"
    assert method.line_start == 6
    assert method.line_end == 8

    assert method.javadoc.description == (
        "Retorna información del cliente."
    )

    assert method.method_body == (
        '    public String descripción() {\n'
        '        return "Información del cliente";\n'
        '    }'
    )


def test_unicode_before_method_on_same_line():
    source = (
        'class Example { String name = "áéíóú"; '
        'public void execute() {} }'
    )

    method = extract_methods_from_source(source)[0]

    assert method.method_name == "execute"
    assert method.method_body == "public void execute() {}"
    assert method.line_start == 1
    assert method.line_end == 1


@pytest.mark.parametrize("line_ending", [
    "\n",
    "\r\n",
])
def test_method_positions_with_line_endings(line_ending):
    source = line_ending.join([
        "class Example {",
        '    @GetMapping("/{id}")',
        "    public int execute() {",
        "        return 10;",
        "    }",
        "}",
    ])

    method = extract_methods_from_source(source)[0]

    assert method.line_start == 2
    assert method.line_end == 5

    assert method.method_body == (
        '    @GetMapping("/{id}")\n'
        '    public int execute() {\n'
        '        return 10;\n'
        '    }'
    )


def test_multiple_methods_on_same_line():
    source = (
        "class Example { "
        "void first() {} "
        "void second() {} "
        "}"
    )

    methods = extract_methods_from_source(source)

    assert len(methods) == 2

    assert methods[0].method_body == "void first() {}"
    assert methods[1].method_body == "void second() {}"

    assert methods[0].line_start == 1
    assert methods[0].line_end == 1
    assert methods[1].line_start == 1
    assert methods[1].line_end == 1


def test_method_between_other_class_members_on_same_line():
    source = (
        "class Example { "
        "int first; "
        "void execute() {} "
        "int second; "
        "}"
    )

    method = extract_methods_from_source(source)[0]

    assert method.method_body == "void execute() {}"


def test_method_with_multiline_modifiers():
    source = """class Example {
    public
    static
    final
    int execute() {
        return 10;
    }
}"""

    method = extract_methods_from_source(source)[0]

    assert method.line_start == 2
    assert method.line_end == 7

    assert method.method_body == (
        "    public\n"
        "    static\n"
        "    final\n"
        "    int execute() {\n"
        "        return 10;\n"
        "    }"
    )

    assert method.signature == "final public static int execute()"


def test_documented_method_line_positions():
    source = """class Example {
    @Override
    public void execute() {
        process();
    }
}"""

    method = extract_classes_from_source(source)[0].methods[0]

    assert method.line_start == 2
    assert method.line_end == 5


def test_method_body_contains_throws_declaration():
    source = """
class Example {

    public void execute()
        throws IOException, IllegalArgumentException {
        process();
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert (
        "throws IOException, IllegalArgumentException"
        in method.method_body
    )

    assert "process();" in method.method_body

    # Preserve the original AI evaluation signature format.
    assert method.signature == "public void execute()"

    documented_method = (
        extract_classes_from_source(source)[0].methods[0]
    )

    assert documented_method.declared_exceptions == [
        "IOException",
        "IllegalArgumentException",
    ]

    assert documented_method.signature == (
        "public void execute() "
        "throws IOException, IllegalArgumentException"
    )


# =========================================================
# TREE-SITTER - ASOCIACION DE JAVADOC
# =========================================================


def test_javadoc_and_method_on_same_line():
    source = (
        "class Example { "
        "/** Executes the operation. */ "
        "public void execute() {} "
        "}"
    )

    method = extract_methods_from_source(source)[0]

    assert method.javadoc.exists
    assert method.javadoc.description == "Executes the operation."
    assert method.method_body == "public void execute() {}"


def test_regular_block_comment_is_not_javadoc():
    source = """
class Example {

    /* Regular block comment. */
    public void execute() {}
}
"""

    method = extract_methods_from_source(source)[0]

    assert not method.javadoc.exists


def test_line_comment_is_not_javadoc():
    source = """
class Example {

    // Regular line comment.
    public void execute() {}
}
"""

    method = extract_methods_from_source(source)[0]

    assert not method.javadoc.exists


def test_field_javadoc_not_associated_with_method():
    source = """
class Example {

    /** Customer identifier. */
    private Long id;

    public void execute() {}
}
"""

    method = extract_methods_from_source(source)[0]

    assert not method.javadoc.exists


def test_all_supported_javadoc_tags():
    raw = """
/**
 * General description.
 *
 * @param id Customer identifier
 * @return Customer found
 * @throws IllegalArgumentException Invalid identifier
 * @author Example Author
 * @since 1.0
 * @deprecated Use another method
 * @purpose Find a customer
 * @inputs Customer identifier
 * @outputs Customer information
 * @example find(10L)
 * @uses CustomerService.find
 * @precondition Identifier must exist
 * @postcondition Customer is returned
 * @sideEffects None
 * @businessRule Only active customers
 * @ticket CRQ-123
 * @requirements REQ-001
 * @notes Additional information
 */
"""

    javadoc = parse_javadoc(raw).to_dict()

    assert javadoc["exists"]
    assert javadoc["description"] == "General description."

    assert javadoc["params"][0]["name"] == "id"
    assert javadoc["params"][0]["description"] == (
        "Customer identifier"
    )

    assert javadoc["return"] == "Customer found"

    assert javadoc["throws"] == [
        "IllegalArgumentException Invalid identifier"
    ]

    assert javadoc["author"] == "Example Author"
    assert javadoc["since"] == "1.0"
    assert javadoc["deprecated"] == "Use another method"
    assert javadoc["purpose"] == "Find a customer"
    assert javadoc["inputs"] == "Customer identifier"
    assert javadoc["outputs"] == "Customer information"
    assert javadoc["example"] == "find(10L)"
    assert javadoc["uses"] == ["CustomerService.find"]
    assert javadoc["precondition"] == "Identifier must exist"
    assert javadoc["postcondition"] == "Customer is returned"
    assert javadoc["sideEffects"] == "None"
    assert javadoc["businessRule"] == "Only active customers"
    assert javadoc["ticket"] == "CRQ-123"
    assert javadoc["requirements"] == "REQ-001"
    assert javadoc["notes"] == "Additional information"


# =========================================================
# TREE-SITTER - TIPOS Y DECLARACIONES ADICIONALES
# =========================================================


def test_fully_qualified_field_types():
    source = """
class Example {

    private com.example.service.CustomerService service;
    private java.util.List<Customer> customers;
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.fields == {
        "service": "com.example.service.CustomerService",
        "customers": "java.util.List<Customer>",
    }


def test_generic_wildcard_types():
    source = """
class Example {

    private List<?> values;
    private List<? extends Customer> customers;
    private List<? super Customer> consumers;
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.fields == {
        "values": "List<?>",
        "customers": "List<? extends Customer>",
        "consumers": "List<? super Customer>",
    }


def test_nested_generic_types():
    source = """
class Example {

    private Map<String, List<Customer>> customers;
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.fields == {
        "customers": "Map<String, List<Customer>>"
    }


def test_multiple_array_dimensions_in_arguments():
    source = """
class Example {

    void execute() {
        save(new String[10][20]);
        save(new Long[10][]);
    }
}
"""

    references = get_references(source)

    assert references[0].argument_types == ["String[][]"]
    assert references[1].argument_types == ["Long[][]"]


def test_array_parameter_declared_after_name():
    source = """
class Example {

    void execute(String values[]) {
        save(values);
    }
}
"""

    method = get_documented_class(source).methods[0]

    assert method.parameters == [
        {"name": "values", "type": "String[]"}
    ]

    assert method.references[0].argument_types == ["String[]"]


def test_array_return_type_declared_after_parameters():
    source = """
class Example {

    String execute()[] {
        return new String[10];
    }
}
"""

    method = extract_methods_from_source(source)[0]

    assert method.return_type == "String[]"
    assert method.signature == "String[] execute()"


def test_annotation_type_declaration():
    source = """
public @interface Example {

    String value();

    int count() default 10;
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.kind == "annotation"
    assert len(documented_class.methods) == 2

    methods = {
        method.name: method
        for method in documented_class.methods
    }

    assert methods["value"].return_type == "String"
    assert methods["count"].return_type == "int"

    assert methods["value"].visibility == "public"
    assert methods["count"].visibility == "public"

    assert not methods["value"].has_body
    assert not methods["count"].has_body

    assert methods["value"].references == []
    assert methods["count"].references == []

    assert extract_methods_from_source(source) == []


def test_enum_methods_and_constructors():
    source = """
enum Example {

    FIRST,
    SECOND;

    Example() {}

    public void execute() {
        validate();
    }

    private void validate() {}
}
"""

    documented_class = get_documented_class(source)

    assert documented_class.kind == "enum"

    assert [
        method.name
        for method in documented_class.methods
    ] == [
        "Example",
        "execute",
        "validate",
    ]

    assert documented_class.methods[0].kind == "constructor"

    methods = extract_methods_from_source(source)

    assert [
        method.method_name
        for method in methods
    ] == [
        "execute",
        "validate",
    ]


def test_ai_evaluation_excludes_nested_and_interface_methods():
    source = """
interface Service {

    default void execute() {}
}

abstract class Example {

    abstract void pending();

    public void execute() {}

    class Inner {

        public void internal() {}
    }
}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 1
    assert methods[0].class_name == "Example"
    assert methods[0].method_name == "execute"


# =========================================================
# TREE-SITTER - TRY-WITH-RESOURCES Y AMBITOS
# =========================================================


def test_try_with_resources_scope():
    source = """
class Example {

    private String resource;

    void execute() {
        try (InputStream resource = open()) {
            save(resource);
        }

        save(resource);
    }
}
"""

    references = get_references(source)

    assert [
        reference.name
        for reference in references
    ] == [
        "open",
        "save",
        "save",
    ]

    assert references[1].argument_types == ["InputStream"]
    assert references[2].argument_types == ["String"]


def test_try_with_resources_multiple_declarations():
    source = """
class Example {

    void execute() {
        try (
            InputStream input = openInput();
            OutputStream output = openOutput()
        ) {
            copy(input, output);
        }
    }
}
"""

    references = get_references(source)

    assert [
        reference.name
        for reference in references
    ] == [
        "openInput",
        "openOutput",
        "copy",
    ]

    assert references[2].argument_types == [
        "InputStream",
        "OutputStream",
    ]


def test_try_with_resources_catch_and_finally_scope():
    source = """
class Example {

    private String resource;

    void execute() {
        try (InputStream resource = open()) {
            save(resource);
        } catch (IOException error) {
            save(resource);
            save(error);
        } finally {
            save(resource);
        }
    }
}
"""

    references = get_references(source)

    assert [
        reference.name
        for reference in references
    ] == [
        "open",
        "save",
        "save",
        "save",
        "save",
    ]

    assert [
        reference.argument_types
        for reference in references[1:]
    ] == [
        ["InputStream"],
        ["String"],
        ["IOException"],
        ["String"],
    ]


def test_try_with_existing_resource():
    source = """
class Example {

    void execute(InputStream input) {
        try (input) {
            save(input);
        }

        save(input);
    }
}
"""

    references = get_references(source)

    assert len(references) == 2

    assert references[0].argument_types == ["InputStream"]
    assert references[1].argument_types == ["InputStream"]


def test_try_with_var_resource():
    source = """
class Example {

    void execute() {
        try (var resource = new CustomerResource()) {
            resource.process();
        }
    }
}
"""

    references = get_references(source)

    assert len(references) == 1

    reference = references[0]

    assert reference.name == "process"
    assert reference.qualifier == "resource"
    assert reference.qualifier_type == "CustomerResource"
    assert reference.qualifier_kind == "instance"


def test_multi_catch_type_remains_unknown():
    source = """
class Example {

    private String error;

    void execute() {
        try {
            process();
        } catch (IOException | SQLException error) {
            save(error);
        }

        save(error);
    }
}
"""

    references = get_references(source)

    assert len(references) == 3

    assert references[0].name == "process"
    assert references[1].argument_types == [""]
    assert references[2].argument_types == ["String"]


# =========================================================
# TREE-SITTER - ERRORES SINTACTICOS
# =========================================================


@pytest.mark.parametrize("source", [
    "public class {",
    "class Example { void execute() {",
    "class Example { void execute() { int value = ; } }",
    "class Example { void execute() { return 10 } }",
])
def test_invalid_java_source(source):
    from analyzer.java_extractor import JavaSyntaxError

    with pytest.raises(JavaSyntaxError):
        extract_methods_from_source(source)

    with pytest.raises(JavaSyntaxError):
        extract_classes_from_source(source)


def test_syntax_error_contains_position():
    from analyzer.java_extractor import JavaSyntaxError

    source = """
class Example {

    void execute() {
        int value = ;
    }
}
"""

    with pytest.raises(JavaSyntaxError) as error:
        extract_classes_from_source(source)

    message = str(error.value)

    assert "line" in message
    assert "column" in message


def test_invalid_source_does_not_return_partial_classes():
    from analyzer.java_extractor import JavaSyntaxError

    source = """
class Valid {

    void execute() {}
}

class Invalid {

    void execute() {
        int value = ;
    }
}
"""

    with pytest.raises(JavaSyntaxError):
        extract_classes_from_source(source)

    with pytest.raises(JavaSyntaxError):
        extract_methods_from_source(source)


def test_semantically_invalid_but_syntactically_valid_source():
    source = """
class Example {

    UnknownType execute() {
        return unknownVariable;
    }
}
"""

    methods = extract_methods_from_source(source)

    assert len(methods) == 1
    assert methods[0].return_type == "UnknownType"
    assert "return unknownVariable;" in methods[0].method_body


def test_empty_java_source():
    assert extract_methods_from_source("") == []
    assert extract_classes_from_source("") == []


def test_java_source_with_only_comments():
    source = """
// Example comment.

/*
 * Another comment.
 */
"""

    assert extract_methods_from_source(source) == []
    assert extract_classes_from_source(source) == []


# =========================================================
# RELACIONES ENTRE INVOCACIONES
# =========================================================


def test_invocation_used_as_argument():
    source = """
class Example {

    void execute(CustomerDTO input) {
        validate(input.getName());
    }
}
"""

    references = get_references(source)

    assert len(references) == 2

    outer, inner = references

    assert outer.name == "validate"
    assert inner.name == "getName"

    assert outer.argument_types == [""]
    assert outer.argument_invocation_ids == [
        inner.invocation_id
    ]

    assert inner.qualifier_type == "CustomerDTO"
    assert outer.invocation_id != inner.invocation_id


def test_multiple_invocations_used_as_arguments():
    source = """
class Example {

    void execute(CustomerDTO input) {
        validate(input.getName(), input.getEmail());
    }
}
"""

    references = get_references(source)

    assert len(references) == 3

    outer, first, second = references

    assert outer.name == "validate"
    assert first.name == "getName"
    assert second.name == "getEmail"

    assert outer.argument_invocation_ids == [
        first.invocation_id,
        second.invocation_id,
    ]


def test_mixed_invocation_and_literal_arguments():
    source = """
class Example {

    void execute(CustomerDTO input) {
        validate(10, input.getName(), true);
    }
}
"""

    outer, inner = get_references(source)

    assert outer.argument_types == [
        "int",
        "",
        "boolean",
    ]

    assert outer.argument_invocation_ids == [
        "",
        inner.invocation_id,
        "",
    ]


def test_nested_invocation_relationships():
    source = """
class Example {

    void execute(CustomerDTO input) {
        validate(normalize(input.getName()));
    }
}
"""

    outer, middle, inner = get_references(source)

    assert outer.name == "validate"
    assert middle.name == "normalize"
    assert inner.name == "getName"

    assert outer.argument_invocation_ids == [
        middle.invocation_id
    ]

    assert middle.argument_invocation_ids == [
        inner.invocation_id
    ]


def test_chained_invocation_relationships():
    source = """
class Example {

    void execute(Customer customer) {
        customer.getAddress().getCity().getName();
    }
}
"""

    first, second, third = get_references(source)

    assert first.name == "getAddress"
    assert second.name == "getCity"
    assert third.name == "getName"

    assert first.qualifier_invocation_id == ""

    assert second.qualifier_invocation_id == (
        first.invocation_id
    )

    assert third.qualifier_invocation_id == (
        second.invocation_id
    )


def test_repeated_invocations_have_different_ids():
    source = """
class Example {

    void execute(CustomerDTO input) {
        validate(input.getName());
        validate(input.getName());
    }
}
"""

    references = get_references(source)

    assert len(references) == 4

    invocation_ids = {
        reference.invocation_id
        for reference in references
    }

    assert len(invocation_ids) == 4
    assert all(invocation_ids)

    assert references[0].argument_invocation_ids == [
        references[1].invocation_id
    ]

    assert references[2].argument_invocation_ids == [
        references[3].invocation_id
    ]


def test_complex_expression_is_not_direct_invocation():
    source = """
class Example {

    void execute(CustomerDTO input) {
        validate(input.getName() + "Example");
    }
}
"""

    outer, inner = get_references(source)

    assert outer.argument_types == [""]
    assert outer.argument_invocation_ids == [""]
    assert inner.name == "getName"


def test_parenthesized_invocation_argument():
    source = """
class Example {

    void execute(CustomerDTO input) {
        validate((input.getName()));
    }
}
"""

    outer, inner = get_references(source)

    assert outer.argument_invocation_ids == [
        inner.invocation_id
    ]


def test_cast_argument_preserves_declared_type():
    source = """
class Example {

    void execute(CustomerDTO input) {
        validate((String) input.getName());
    }
}
"""

    outer, inner = get_references(source)

    assert outer.argument_types == ["String"]
    assert outer.argument_invocation_ids == [""]
    assert inner.name == "getName"


def test_parenthesized_chained_invocation():
    source = """
class Example {

    void execute(Customer customer) {
        (customer.getAddress()).getCity();
    }
}
"""

    first, second = get_references(source)

    assert first.name == "getAddress"
    assert second.name == "getCity"

    assert second.qualifier_invocation_id == (
        first.invocation_id
    )


def test_invocation_ids_with_unicode():
    source = """
class Example {

    void execute(CustomerDTO input) {
        String descripción = "Información";
        validate(input.getName());
        validate(input.getEmail());
    }
}
"""

    references = get_references(source)

    assert len(references) == 4

    assert len({
        reference.invocation_id
        for reference in references
    }) == 4

    assert references[0].argument_invocation_ids == [
        references[1].invocation_id
    ]

    assert references[2].argument_invocation_ids == [
        references[3].invocation_id
    ]
