
from analyzer.java_extractor import extract_classes_from_source
from analyzer.project_extractor import group_classes_by_package
from analyzer.reference_resolver import resolve_project_references


def resolve_source(source):
    classes = extract_classes_from_source(source)
    packages = group_classes_by_package(classes)

    statistics = resolve_project_references(packages)

    return classes, statistics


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
