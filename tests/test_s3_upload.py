from io import BytesIO
from unittest.mock import patch
from app.services.s3_operations import process_and_save_dataset

def test_dataset_upload(session):
    with patch("app.services.s3_operations.upload_file_to_s3", return_value=True):
        dataset = process_and_save_dataset(session, 1, BytesIO(b"x,y\n1,2\n3,4"),
                                           "data.csv", "test-bucket", "test")
    assert dataset.row_count == 2
    assert dataset.s3_key.startswith("1/datasets/")
