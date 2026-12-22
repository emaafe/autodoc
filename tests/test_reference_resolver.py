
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
    assert statistics["resolved"] == 2
    assert statistics["unresolved"] == 0

    assert references[0].resolved
    assert references[1].resolved

    assert references[0].target_id == get_method(
        classes, "Service", "find"
    ).id

    assert references[1].target_id == get_method(
        classes, "Customer", "getName"
    ).id

    assert references[1].qualifier_type == "Customer"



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


# =========================================================
# PROPAGACION DE TIPOS DE RETORNO
# =========================================================


def test_return_type_used_as_argument():
    source = """
class Example {

    void execute() {
        validate(getName());
    }

    String getName() {
        return "";
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["total"] == 2
    assert statistics["resolved"] == 2

    assert references[0].argument_types == [
        "java.lang.String"
    ]

    assert references[0].target_id.endswith(
        "validate(String)"
    )

    assert references[1].target_id.endswith(
        "getName()"
    )


def test_return_type_selects_correct_overload():
    source = """
class Example {

    void execute() {
        validate(getName());
    }

    String getName() {
        return "";
    }

    void validate(String value) {}

    void validate(Long value) {}
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 2
    assert reference.target_id.endswith("validate(String)")


def test_primitive_return_type_propagation():
    source = """
class Example {

    void execute() {
        validate(getCount());
    }

    int getCount() {
        return 10;
    }

    void validate(int value) {}

    void validate(long value) {}
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 2
    assert reference.argument_types == ["int"]
    assert reference.target_id.endswith("validate(int)")


def test_array_return_type_propagation():
    source = """
class Example {

    void execute() {
        validate(getValues());
    }

    String[] getValues() {
        return null;
    }

    void validate(String[] values) {}

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 2

    assert reference.argument_types == [
        "java.lang.String[]"
    ]

    assert reference.target_id.endswith(
        "validate(String[])"
    )


def test_multiple_return_types_used_as_arguments():
    source = """
class Example {

    void execute() {
        validate(getName(), getCount());
    }

    String getName() {
        return "";
    }

    int getCount() {
        return 10;
    }

    void validate(String name, int count) {}
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["total"] == 3
    assert statistics["resolved"] == 3

    assert reference.argument_types == [
        "java.lang.String",
        "int",
    ]

    assert reference.target_id.endswith(
        "validate(String,int)"
    )


def test_nested_return_type_propagation():
    source = """
class Example {

    void execute() {
        validate(normalize(getName()));
    }

    String getName() {
        return "";
    }

    String normalize(String value) {
        return value;
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["total"] == 3
    assert statistics["resolved"] == 3

    assert references[0].target_id.endswith(
        "validate(String)"
    )

    assert references[1].target_id.endswith(
        "normalize(String)"
    )

    assert references[2].target_id.endswith(
        "getName()"
    )


def test_multiple_chained_invocations():
    source = """
class City {

    String getName() {
        return "";
    }
}

class Address {

    City getCity() {
        return null;
    }
}

class Customer {

    Address getAddress() {
        return null;
    }
}

class Example {

    void execute(Customer customer) {
        customer.getAddress().getCity().getName();
    }
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["total"] == 3
    assert statistics["resolved"] == 3

    assert references[0].target_id == get_method(
        classes, "Customer", "getAddress"
    ).id

    assert references[1].target_id == get_method(
        classes, "Address", "getCity"
    ).id

    assert references[2].target_id == get_method(
        classes, "City", "getName"
    ).id


def test_chained_invocation_used_as_argument():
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

class Example {

    void execute(Service service, Long id) {
        validate(service.find(id).getName());
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["total"] == 3
    assert statistics["resolved"] == 3

    assert references[0].target_id.endswith(
        "validate(String)"
    )

    assert references[0].argument_types == [
        "java.lang.String"
    ]


def test_interface_return_type_propagation():
    source = """
interface Service {

    String getName();
}

class Example {

    void execute(Service service) {
        validate(service.getName());
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 2
    assert reference.target_id.endswith("validate(String)")


def test_inherited_return_type_propagation():
    source = """
class Parent {

    protected String getName() {
        return "";
    }
}

class Example extends Parent {

    void execute() {
        validate(super.getName());
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 2
    assert reference.target_id.endswith("validate(String)")


def test_return_type_uses_declaring_class_imports():
    sources = {
        "FirstCustomer.java": """
package first;

public class Customer {}
""",
        "SecondCustomer.java": """
package second;

public class Customer {}
""",
        "Service.java": """
package service;

import first.Customer;

public class Service {

    public Customer find() {
        return null;
    }
}
""",
        "Controller.java": """
package client;

import second.Customer;
import service.Service;

class Controller {

    void execute(Service service) {
        save(service.find());
    }

    void save(first.Customer customer) {}

    void save(Customer customer) {}
}
""",
    }

    classes, statistics = resolve_sources(sources)

    reference = get_method(
        classes, "client.Controller", "execute"
    ).references[0]

    assert statistics["resolved"] == 2
    assert reference.argument_types == ["first.Customer"]

    assert reference.target_id.endswith(
        "save(first.Customer)"
    )


def test_chained_return_type_uses_declaring_class_imports():
    sources = {
        "FirstCustomer.java": """
package first;

public class Customer {

    public String getName() {
        return "";
    }
}
""",
        "SecondCustomer.java": """
package second;

public class Customer {

    public String getName() {
        return "";
    }
}
""",
        "Service.java": """
package service;

import first.Customer;

public class Service {

    public Customer find() {
        return null;
    }
}
""",
        "Controller.java": """
package client;

import second.Customer;
import service.Service;

class Controller {

    void execute(Service service) {
        service.find().getName();
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    references = get_method(
        classes, "client.Controller", "execute"
    ).references

    assert statistics["resolved"] == 2

    assert references[1].target_id == get_method(
        classes, "first.Customer", "getName"
    ).id

    assert references[1].qualifier_type == "first.Customer"


def test_external_return_type_remains_unknown():
    source = """
class Example {

    void execute(ExternalService service) {
        validate(service.getName());
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["total"] == 2
    assert statistics["resolved"] == 0

    assert references[0].argument_types == [""]
    assert not references[0].resolved
    assert not references[1].resolved


def test_ambiguous_return_type_remains_unknown():
    source = """
class Example {

    void execute() {
        validate(find(null));
    }

    String find(String value) {
        return "";
    }

    Long find(Long value) {
        return null;
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["resolved"] == 0
    assert references[0].argument_types == [""]
    assert not references[0].resolved


def test_incompatible_propagated_return_type():
    source = """
class Example {

    void execute() {
        validate(getCount());
    }

    int getCount() {
        return 10;
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["total"] == 2
    assert statistics["resolved"] == 1

    assert references[0].argument_types == ["int"]
    assert not references[0].resolved
    assert references[1].resolved


def test_generic_return_type_remains_unknown():
    source = """
class Service<T> {

    T find() {
        return null;
    }
}

class Example {

    void execute(Service<String> service) {
        validate(service.find());
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["resolved"] == 1
    assert references[0].argument_types == [""]
    assert not references[0].resolved
    assert references[1].resolved


def test_parameterized_return_type_remains_unknown():
    source = """
class Example {

    void execute() {
        validate(getValues());
    }

    java.util.List<String> getValues() {
        return null;
    }

    void validate(java.util.List<String> values) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["resolved"] == 1
    assert references[0].argument_types == [""]
    assert not references[0].resolved


def test_void_return_type_is_not_propagated():
    source = """
class Example {

    void execute() {
        validate(process());
    }

    void process() {}

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["resolved"] == 1
    assert references[0].argument_types == [""]
    assert not references[0].resolved
    assert references[1].resolved


def test_chain_stops_at_external_method():
    source = """
class Customer {

    String getName() {
        return "";
    }
}

class Example {

    void execute(Customer customer) {
        customer.getName().trim().isEmpty();
    }
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["total"] == 3
    assert statistics["resolved"] == 1

    assert references[0].resolved
    assert not references[1].resolved
    assert not references[2].resolved


def test_complex_argument_expression_remains_unknown():
    source = """
class Example {

    void execute() {
        validate(getName() + "Example");
    }

    String getName() {
        return "";
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["resolved"] == 1
    assert references[0].argument_types == [""]
    assert not references[0].resolved
    assert references[1].resolved


def test_var_return_type_inference_remains_unsupported():
    source = """
class Customer {

    String getName() {
        return "";
    }
}

class Example {

    void execute() {
        var customer = find();
        customer.getName();
    }

    Customer find() {
        return null;
    }
}
"""

    classes, statistics = resolve_source(source)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert statistics["resolved"] == 1
    assert references[0].resolved
    assert not references[1].resolved


def test_nested_resolution_is_repeatable():
    source = """
class Example {

    void execute() {
        validate(getName());
    }

    String getName() {
        return "";
    }

    void validate(String value) {}
}
"""

    classes = extract_classes_from_source(source)
    packages = group_classes_by_package(classes)

    first = resolve_project_references(packages)
    second = resolve_project_references(packages)

    assert first == second

    assert second == {
        "total": 2,
        "resolved": 2,
        "unresolved": 0,
    }


def test_nested_resolution_does_not_preserve_stale_types():
    source = """
class Example {

    void execute() {
        validate(getName());
    }

    String getName() {
        return "";
    }

    void validate(String value) {}
}
"""

    classes = extract_classes_from_source(source)
    packages = group_classes_by_package(classes)

    first = resolve_project_references(packages)

    assert first["resolved"] == 2

    documented_class = get_class(classes, "Example")

    documented_class.methods = [
        method
        for method in documented_class.methods
        if method.name != "getName"
    ]

    second = resolve_project_references(packages)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert second["resolved"] == 0
    assert references[0].argument_types == [""]
    assert references[0].target_id == ""


def test_chained_resolution_does_not_preserve_stale_types():
    source = """
class Customer {

    String getName() {
        return "";
    }
}

class Service {

    Customer find() {
        return null;
    }
}

class Example {

    void execute(Service service) {
        service.find().getName();
    }
}
"""

    classes = extract_classes_from_source(source)
    packages = group_classes_by_package(classes)

    first = resolve_project_references(packages)

    assert first["resolved"] == 2

    service = get_class(classes, "Service")
    service.methods = []

    second = resolve_project_references(packages)

    references = get_method(
        classes, "Example", "execute"
    ).references

    assert second["resolved"] == 0
    assert references[1].qualifier_type == ""
    assert references[1].qualifier_kind == "expression"
    assert references[1].target_id == ""


def test_parenthesized_return_type_propagation():
    source = """
class Example {

    void execute() {
        validate((getName()));
    }

    String getName() {
        return "";
    }

    void validate(String value) {}
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 2
    assert reference.target_id.endswith("validate(String)")


def test_cast_argument_does_not_use_original_return_type():
    source = """
class Example {

    void execute() {
        validate((String) getValue());
    }

    Object getValue() {
        return null;
    }

    void validate(String value) {}

    void validate(Object value) {}
}
"""

    classes, statistics = resolve_source(source)

    reference = get_method(
        classes, "Example", "execute"
    ).references[0]

    assert statistics["resolved"] == 2
    assert reference.argument_types == ["String"]
    assert reference.target_id.endswith("validate(String)")


# =========================================================
# CASO REAL - CUSTOMER VALIDATOR
# =========================================================


def test_customer_validator_nested_getters():
    sources = {
        "CustomerDTO.java": """
package com.example.dto;

public class CustomerDTO {

    private String name;
    private String email;

    public String getName() {
        return name;
    }

    public String getEmail() {
        return email;
    }
}
""",
        "CustomerValidator.java": """
package com.example.util;

public final class CustomerValidator {

    public static void requireText(String value) {}
}
""",
        "CustomerServiceImpl.java": """
package com.example.service;

import com.example.dto.CustomerDTO;
import com.example.util.CustomerValidator;

public class CustomerServiceImpl {

    public void create(CustomerDTO input) {
        CustomerValidator.requireText(input.getName());
        CustomerValidator.requireText(input.getEmail());
    }
}
""",
    }

    classes, statistics = resolve_sources(sources)

    references = get_method(
        classes,
        "com.example.service.CustomerServiceImpl",
        "create"
    ).references

    validator = get_method(
        classes,
        "com.example.util.CustomerValidator",
        "requireText"
    )

    assert statistics == {
        "total": 4,
        "resolved": 4,
        "unresolved": 0,
    }

    assert references[0].target_id == validator.id
    assert references[2].target_id == validator.id

    assert references[0].argument_types == [
        "java.lang.String"
    ]

    assert references[2].argument_types == [
        "java.lang.String"
    ]

    assert references[1].target_id.endswith("getName()")
    assert references[3].target_id.endswith("getEmail()")
