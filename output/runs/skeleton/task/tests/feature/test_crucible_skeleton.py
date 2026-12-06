def test_req1_marker():
    from click.utils import crucible_skeleton_marker

    assert crucible_skeleton_marker() == "crucible"


def test_req2_marker_type():
    from click.utils import crucible_skeleton_marker

    assert isinstance(crucible_skeleton_marker(), str)
