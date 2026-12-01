def test_leave_package_importable():
    import leave

    assert leave.__name__ == "leave"
