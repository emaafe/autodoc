
import pytest

from analyzer.java_extractor import extract_classes_from_source
from analyzer.project_extractor import group_classes_by_package
from analyzer.reference_resolver import resolve_project_references


# =========================================================
# HELPERS
# =========================================================


def resolve_source(source):
    classes = extract_classes_from_source(source)
    packages = group_classes_by_package(classes)

    statistics = resolve_project_references(packages)

    return classes, statistics


def resolve_sources(sources):
    classes = []

    for file_path, source in sources.items():
        classes.extend(
            extract_classes_from_source(
                source,
                file_path=file_path
            )
        )

    packages = group_classes_by_package(classes)

    statistics = resolve_project_references(packages)

    return classes, statistics


def get_class(classes, qualified_name):
    return next(
        item
        for item in classes
        if item.qualified_name == qualified_name
    )


def get_method(classes, qualified_name, method_name):
    documented_class = get_class(classes, qualified_name)

    return next(
        method
        for method in documented_class.methods
        if method.name == method_name
    )


# =========================================================
# PRUEBAS EXISTENTES
# =========================================================


def test_same_class_reference():
    source = """
class A {

    void execute() {
        validate();
    }

    void validate() {
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = classes[0].methods[0].references[0]
    target = classes[0].methods[1]

    assert statistics == {
        "total": 1,
        "resolved": 1,
        "unresolved": 0
    }

    assert reference.resolved
    assert reference.target_id == target.id


def test_overloaded_methods():
    source = """
class A {

    void execute() {
        save(10);
        save(true);
    }

    void save(int x) {
    }

    void save(boolean x) {
    }
}
"""

    classes, statistics = resolve_source(source)

    references = classes[0].methods[0].references

    assert statistics["total"] == 2
    assert statistics["resolved"] == 2

    assert references[0].target_id.endswith("save(int)")
    assert references[1].target_id.endswith("save(boolean)")


def test_inherited_and_external_references():
    source = """
class Parent {

    protected void validate() {
    }
}

class Child extends Parent {

    void execute() {
        super.validate();
        repository.save();
    }
}
"""

    classes, statistics = resolve_source(source)

    references = classes[1].methods[0].references

    assert statistics["total"] == 2
    assert statistics["resolved"] == 1
    assert statistics["unresolved"] == 1

    assert references[0].resolved
    assert references[0].target_id == classes[0].methods[0].id

    assert not references[1].resolved
    assert references[1].target_id == ""


def test_ambiguous_overloads():
    source = """
class A {

    void execute(Object value) {
        save(value);
    }

    void save(String x) {
    }

    void save(Integer x) {
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = classes[0].methods[0].references[0]

    assert statistics["resolved"] == 0
    assert statistics["unresolved"] == 1

    assert not reference.resolved
    assert reference.target_id == ""


def test_recursive_method():
    source = """
class A {

    void execute() {
        execute();
    }
}
"""

    classes, statistics = resolve_source(source)

    method = classes[0].methods[0]

    assert statistics["resolved"] == 1
    assert method.references[0].target_id == method.id


def test_qualified_reference_remains_unresolved():
    source = """
class A {

    void execute() {
        repository.save();
    }

    void save() {
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = classes[0].methods[0].references[0]

    assert statistics["resolved"] == 0
    assert not reference.resolved


# =========================================================
# REFERENCIAS A OBJETOS
# =========================================================


def test_reference_on_field():
    source = """
class Service {

    void find(Long id) {
    }
}

class Controller {

    private Service service;

    void execute(Long id) {
        service.find(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    method = get_method(classes, "Controller", "execute")
    target = get_method(classes, "Service", "find")

    assert statistics["resolved"] == 1
    assert method.references[0].target_id == target.id


def test_reference_on_parameter():
    source = """
class Service {

    void find(Long id) {
    }
}

class Controller {

    void execute(Service service, Long id) {
        service.find(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Controller", "execute"
    ).references[0]

    assert statistics["resolved"] == 1
    assert reference.target_id.endswith("find(Long)")


def test_reference_on_local_variable():
    source = """
class Service {

    void find(Long id) {
    }
}

class Controller {

    void execute(Long id) {
        Service service = new Service();
        service.find(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 1

    reference = get_method(
        classes, "Controller", "execute"
    ).references[0]

    assert reference.target_id.endswith("find(Long)")


def test_explicit_this_field():
    source = """
class Service {

    void find(Long id) {
    }
}

class Controller {

    private Service service;

    void execute(Long id) {
        this.service.find(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 1

    reference = get_method(
        classes, "Controller", "execute"
    ).references[0]

    assert reference.target_id.endswith("find(Long)")


def test_explicit_this_method():
    source = """
class Example {

    void execute(Long id) {
        this.validate(id);
    }

    void validate(Long id) {
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 1

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert reference.target_id.endswith("validate(Long)")


def test_parameter_argument_resolution():
    source = """
class Example {

    void execute(Long id) {
        save(id);
    }

    void save(Long id) {
    }

    void save(String id) {
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 1
    assert reference.target_id.endswith("save(Long)")


def test_local_argument_resolution():
    source = """
class Example {

    void execute() {
        String value = "test";
        save(value);
    }

    void save(String value) {
    }

    void save(Integer value) {
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 1
    assert reference.target_id.endswith("save(String)")


# =========================================================
# AMBITOS DE VARIABLES
# =========================================================


def test_field_shadowed_by_parameter():
    source = """
class FirstService {

    void find() {
    }
}

class SecondService {

    void find() {
    }
}

class Controller {

    private FirstService service;

    void execute(SecondService service) {
        service.find();
        this.service.find();
    }
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Controller", "execute"
    ).references

    first = get_method(classes, "FirstService", "find")
    second = get_method(classes, "SecondService", "find")

    assert statistics["resolved"] == 2

    assert references[0].target_id == second.id
    assert references[1].target_id == first.id


def test_block_scope_resolution():
    source = """
class FirstService {

    void find() {
    }
}

class SecondService {

    void find() {
    }
}

class Controller {

    private FirstService service;

    void execute() {
        service.find();

        {
            SecondService service = new SecondService();
            service.find();
        }

        service.find();
    }
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Controller", "execute"
    ).references

    first = get_method(classes, "FirstService", "find")
    second = get_method(classes, "SecondService", "find")

    assert statistics["resolved"] == 3

    assert [
        reference.target_id
        for reference in references
    ] == [
        first.id,
        second.id,
        first.id,
    ]


# =========================================================
# IMPORTACIONES Y PAQUETES
# =========================================================


def test_explicit_import():
    sources = {
        "Service.java": """
package com.example.service;

public class Service {

    public void find(Long id) {
    }
}
""",
        "Controller.java": """
package com.example.controller;

import com.example.service.Service;

public class Controller {

    private Service service;

    public void execute(Long id) {
        service.find(id);
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    reference = get_method(
        classes,
        "com.example.controller.Controller",
        "execute"
    ).references[0]

    target = get_method(
        classes,
        "com.example.service.Service",
        "find"
    )

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_fully_qualified_object_type():
    sources = {
        "Service.java": """
package com.example.service;

public class Service {

    public void find() {
    }
}
""",
        "Controller.java": """
package com.example.controller;

class Controller {

    private com.example.service.Service service;

    void execute() {
        service.find();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 1


def test_wildcard_import():
    sources = {
        "Service.java": """
package com.example.service;

public class Service {

    public void find() {
    }
}
""",
        "Controller.java": """
package com.example.controller;

import com.example.service.*;

class Controller {

    private Service service;

    void execute() {
        service.find();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 1


def test_same_package_resolution():
    sources = {
        "Service.java": """
package com.example;

class Service {

    void find() {
    }
}
""",
        "Controller.java": """
package com.example;

class Controller {

    private Service service;

    void execute() {
        service.find();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 1


def test_same_class_name_in_different_packages():
    sources = {
        "FirstService.java": """
package first;

public class Service {

    public void find() {
    }
}
""",
        "SecondService.java": """
package second;

public class Service {

    public void find() {
    }
}
""",
        "Controller.java": """
package client;

import second.Service;

class Controller {

    private Service service;

    void execute() {
        service.find();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    reference = get_method(
        classes, "client.Controller", "execute"
    ).references[0]

    target = get_method(
        classes, "second.Service", "find"
    )

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_ambiguous_wildcard_imports():
    sources = {
        "FirstService.java": """
package first;

public class Service {

    public void find() {
    }
}
""",
        "SecondService.java": """
package second;

public class Service {

    public void find() {
    }
}
""",
        "Controller.java": """
package client;

import first.*;
import second.*;

class Controller {

    private Service service;

    void execute() {
        service.find();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 0
    assert statistics["unresolved"] == 1


def test_missing_import_does_not_use_global_name():
    sources = {
        "Service.java": """
package external;

public class Service {

    public void find() {
    }
}
""",
        "Controller.java": """
package client;

class Controller {

    private Service service;

    void execute() {
        service.find();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 0


def test_external_explicit_import_has_priority():
    sources = {
        "Service.java": """
package client;

class Service {

    public void find() {
    }
}
""",
        "Controller.java": """
package client;

import external.Service;

class Controller {

    private Service service;

    void execute() {
        service.find();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 0


# =========================================================
# METODOS ESTATICOS
# =========================================================


def test_static_method_reference():
    source = """
class Validator {

    static void validate(Long id) {
    }
}

class Controller {

    void execute(Long id) {
        Validator.validate(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Controller", "execute"
    ).references[0]

    target = get_method(classes, "Validator", "validate")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_static_reference_does_not_match_instance_method():
    source = """
class Validator {

    void validate() {
    }
}

class Controller {

    void execute() {
        Validator.validate();
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 0


def test_imported_static_method():
    sources = {
        "Validator.java": """
package utils;

public class Validator {

    public static void validate(Long id) {
    }
}
""",
        "Controller.java": """
package client;

import static utils.Validator.validate;

class Controller {

    void execute(Long id) {
        validate(id);
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    reference = get_method(
        classes, "client.Controller", "execute"
    ).references[0]

    target = get_method(
        classes, "utils.Validator", "validate"
    )

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_wildcard_static_import():
    sources = {
        "Validator.java": """
package utils;

public class Validator {

    public static void validate() {
    }
}
""",
        "Controller.java": """
package client;

import static utils.Validator.*;

class Controller {

    void execute() {
        validate();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 1


def test_ambiguous_static_imports():
    sources = {
        "First.java": """
package utils;

public class First {

    public static void validate() {
    }
}
""",
        "Second.java": """
package utils;

public class Second {

    public static void validate() {
    }
}
""",
        "Controller.java": """
package client;

import static utils.First.*;
import static utils.Second.*;

class Controller {

    void execute() {
        validate();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 0
    assert statistics["unresolved"] == 1


# =========================================================
# INTERFACES
# =========================================================


def test_interface_reference():
    source = """
interface Service {

    void find(Long id);
}

class Controller {

    private Service service;

    void execute(Long id) {
        service.find(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Controller", "execute"
    ).references[0]

    target = get_method(classes, "Service", "find")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id
    assert not target.has_body


def test_interface_reference_does_not_assume_implementation():
    source = """
interface Service {

    void find(Long id);
}

class FirstService implements Service {

    public void find(Long id) {
    }
}

class SecondService implements Service {

    public void find(Long id) {
    }
}

class Controller {

    private Service service;

    void execute(Long id) {
        service.find(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Controller", "execute"
    ).references[0]

    target = get_method(classes, "Service", "find")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_inherited_interface_method():
    source = """
interface Parent {

    void find(Long id);
}

interface Service extends Parent {
}

class Controller {

    private Service service;

    void execute(Long id) {
        service.find(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Controller", "execute"
    ).references[0]

    target = get_method(classes, "Parent", "find")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


# =========================================================
# HERENCIA
# =========================================================


def test_inherited_method_without_super():
    source = """
class Parent {

    protected void validate(Long id) {
    }
}

class Child extends Parent {

    void execute(Long id) {
        validate(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Child", "execute"
    ).references[0]

    target = get_method(classes, "Parent", "validate")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_multilevel_inheritance():
    source = """
class Grandparent {

    protected void validate() {
    }
}

class Parent extends Grandparent {
}

class Child extends Parent {

    void execute() {
        super.validate();
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Child", "execute"
    ).references[0]

    target = get_method(
        classes, "Grandparent", "validate"
    )

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_inherited_method_on_object():
    source = """
class Parent {

    public void validate() {
    }
}

class Service extends Parent {
}

class Controller {

    private Service service;

    void execute() {
        service.validate();
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Controller", "execute"
    ).references[0]

    target = get_method(classes, "Parent", "validate")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_overridden_method():
    source = """
class Parent {

    public void validate(Long id) {
    }
}

class Child extends Parent {

    public void validate(Long id) {
    }

    void execute(Long id) {
        validate(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Child", "execute"
    ).references[0]

    target = get_method(classes, "Child", "validate")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_super_uses_parent_implementation():
    source = """
class Parent {

    public void validate() {
    }
}

class Child extends Parent {

    public void validate() {
    }

    void execute() {
        super.validate();
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Child", "execute"
    ).references[0]

    target = get_method(classes, "Parent", "validate")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_inherited_overload():
    source = """
class Parent {

    public void save(Long id) {
    }
}

class Child extends Parent {

    public void save(String name) {
    }

    void execute(Long id) {
        save(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Child", "execute"
    ).references[0]

    target = get_method(classes, "Parent", "save")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_imported_parent_class():
    sources = {
        "Parent.java": """
package base;

public class Parent {

    protected void validate() {
    }
}
""",
        "Child.java": """
package client;

import base.Parent;

class Child extends Parent {

    void execute() {
        super.validate();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 1


# =========================================================
# VISIBILIDAD
# =========================================================


def test_private_method_same_class():
    source = """
class Example {

    void execute() {
        validate();
    }

    private void validate() {
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 1


def test_private_method_other_class():
    source = """
class Service {

    private void validate() {
    }
}

class Controller {

    private Service service;

    void execute() {
        service.validate();
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 0


def test_private_parent_method():
    source = """
class Parent {

    private void validate() {
    }
}

class Child extends Parent {

    void execute() {
        super.validate();
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 0


def test_package_visibility_different_packages():
    sources = {
        "Service.java": """
package service;

public class Service {

    void validate() {
    }
}
""",
        "Controller.java": """
package client;

import service.Service;

class Controller {

    private Service service;

    void execute() {
        service.validate();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 0


# =========================================================
# TIPOS Y SOBRECARGAS
# =========================================================


def test_qualified_and_simple_argument_types():
    source = """
class Example {

    void execute(java.lang.Long id) {
        save(id);
    }

    void save(Long id) {
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 1


def test_imported_argument_type():
    sources = {
        "Customer.java": """
package model;

public class Customer {
}
""",
        "Service.java": """
package service;

import model.Customer;

public class Service {

    public void save(Customer customer) {
    }
}
""",
        "Controller.java": """
package client;

import service.Service;

class Controller {

    private Service service;

    void execute(model.Customer customer) {
        service.save(customer);
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    assert statistics["resolved"] == 1


def test_different_types_with_same_simple_name():
    sources = {
        "FirstCustomer.java": """
package first;

public class Customer {
}
""",
        "SecondCustomer.java": """
package second;

public class Customer {
}
""",
        "Service.java": """
package service;

public class Service {

    public void save(first.Customer customer) {
    }

    public void save(second.Customer customer) {
    }
}
""",
        "Controller.java": """
package client;

import second.Customer;
import service.Service;

class Controller {

    private Service service;

    void execute(Customer customer) {
        service.save(customer);
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    reference = get_method(
        classes, "client.Controller", "execute"
    ).references[0]

    assert statistics["resolved"] == 1
    assert reference.target_id.endswith(
        "save(second.Customer)"
    )


def test_array_argument():
    source = """
class Example {

    void execute(String[] values) {
        save(values);
    }

    void save(String[] values) {
    }

    void save(String value) {
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 1
    assert reference.target_id.endswith("save(String[])")


def test_generic_receiver_with_concrete_parameter():
    source = """
class Service<T> {

    void find(Long id) {
    }
}

class Controller {

    private Service<String> service;

    void execute(Long id) {
        service.find(id);
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 1


def test_generic_type_substitution_remains_unresolved():
    source = """
class Service<T> {

    void save(T value) {
    }
}

class Controller {

    private Service<String> service;

    void execute(String value) {
        service.save(value);
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 0


@pytest.mark.parametrize("argument", [
    "null",
    "getValue()",
    "10 + 20",
])
def test_unknown_argument_type_remains_unresolved(argument):
    source = f"""
class Example {{

    void execute() {{
        save({argument});
    }}

    void save(String value) {{
    }}
}}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert not reference.resolved
    assert reference.target_id == ""


def test_varargs_remains_unresolved():
    source = """
class Example {

    void execute() {
        save("first", "second");
    }

    void save(String... values) {
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 0


def test_incompatible_argument_type():
    source = """
class Example {

    void execute(String value) {
        save(value);
    }

    void save(Long value) {
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 0


# =========================================================
# REFERENCIAS EXTERNAS Y EXPRESIONES
# =========================================================


def test_external_library_reference():
    source = """
import java.util.List;

class Example {

    private List<String> values;

    void execute() {
        values.clear();
    }
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 0
    assert not reference.resolved
    assert reference.target_id == ""


def test_chained_invocation():
    source = """
class Customer {

    String getName() {
        return "";
    }
}

class Service {

    Customer find(Long id) {
        return null;
    }
}

class Controller {

    private Service service;

    void execute(Long id) {
        service.find(id).getName();
    }
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Controller", "execute"
    ).references

    assert statistics["total"] == 2
    assert statistics["resolved"] == 1
    assert statistics["unresolved"] == 1

    assert references[0].resolved
    assert not references[1].resolved


def test_unknown_object_does_not_resolve_local_method():
    source = """
class Example {

    void execute() {
        external.save();
    }

    void save() {
    }
}
"""

    classes, statistics = resolve_source(source)

    assert statistics["resolved"] == 0


def test_resolution_is_repeatable():
    source = """
class Service {

    void find(Long id) {
    }
}

class Controller {

    private Service service;

    void execute(Long id) {
        service.find(id);
    }
}
"""

    classes = extract_classes_from_source(source)
    packages = group_classes_by_package(classes)

    first = resolve_project_references(packages)
    second = resolve_project_references(packages)

    assert first == second

    assert second == {
        "total": 1,
        "resolved": 1,
        "unresolved": 0,
    }


# =========================================================
# INDEPENDENCIA DEL FRAMEWORK
# =========================================================


@pytest.mark.parametrize("annotation", [
    "",
    "@Autowired",
    "@Inject",
    "@Resource",
])
def test_framework_independent_resolution(annotation):
    source = f"""
interface Service {{

    void find(Long id);
}}

class Controller {{

    {annotation}
    private Service service;

    void execute(Long id) {{
        service.find(id);
    }}
}}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Controller", "execute"
    ).references[0]

    target = get_method(classes, "Service", "find")

    assert statistics["resolved"] == 1
    assert reference.target_id == target.id


def test_customer_controller_service_reference():
    sources = {
        "CustomerDTO.java": """
package com.example.dto;

public class CustomerDTO {
}
""",
        "CustomerService.java": """
package com.example.service;

import com.example.dto.CustomerDTO;

public interface CustomerService {

    CustomerDTO find(Long id);

    void deactivate(Long id);
}
""",
        "CustomerController.java": """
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

    @DeleteMapping("/{id}/deactivate")
    public void deactivate(@PathVariable Long id) {
        service.deactivate(id);
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    controller_find = get_method(
        classes,
        "com.example.controller.CustomerController",
        "find"
    )

    controller_deactivate = get_method(
        classes,
        "com.example.controller.CustomerController",
        "deactivate"
    )

    service_find = get_method(
        classes,
        "com.example.service.CustomerService",
        "find"
    )

    service_deactivate = get_method(
        classes,
        "com.example.service.CustomerService",
        "deactivate"
    )

    assert statistics == {
        "total": 2,
        "resolved": 2,
        "unresolved": 0,
    }

    assert (
        controller_find.references[0].target_id
        == service_find.id
    )

    assert (
        controller_deactivate.references[0].target_id
        == service_deactivate.id
    )
