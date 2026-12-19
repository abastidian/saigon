import shutil
from pathlib import Path
from unittest.mock import Mock, patch
from saigon.aws.s3 import (
    s3_object_to_file, s3_virtual_host_object_url,
    s3_object_descriptor_from_event
)


class TestAwsS3:
    def test_s3_object_to_file(self):
        mock_client = Mock()
        mock_body = Mock()
        mock_body.iter_chunks.return_value = [b"chunk1", b"chunk2"]
        mock_client.get_object.return_value = {'Body': mock_body}

        with patch('saigon.aws.s3.mkdtemp') as mock_mkdtemp:
            import tempfile
            real_tmp = tempfile.mkdtemp()
            mock_mkdtemp.return_value = real_tmp

            try:
                dest = s3_object_to_file(
                    mock_client, Bucket="b", Key="k/file.txt"
                )
                assert dest.name == "file.txt"
                assert dest.parent == Path(real_tmp) / "k"
                assert dest.read_bytes() == b"chunk1chunk2"
            finally:
                shutil.rmtree(real_tmp)

    def test_s3_object_to_file_rejects_traversal(self):
        mock_client = Mock()
        mock_client.get_object.return_value = {'Body': Mock(iter_chunks=lambda: [b'x'])}
        import pytest
        with pytest.raises(ValueError, match='Unsafe'):
            s3_object_to_file(mock_client, Bucket="b", Key="../etc/passwd")

    def test_s3_virtual_host_object_url(self):
        url = s3_virtual_host_object_url("us-east-1", "my-bucket", "my-key")
        assert url == "https://my-bucket.s3.us-east-1.amazonaws.com/my-key"

        url_no_key = s3_virtual_host_object_url("us-east-1", "my-bucket")
        assert url_no_key == "https://my-bucket.s3.us-east-1.amazonaws.com"

    def test_s3_object_descriptor_from_event(self):
        event = {
            'bucket': {'name': 'my-bucket'},
            'object': {'key': 'my-key'}
        }
        desc = s3_object_descriptor_from_event(event)
        assert desc == {'Bucket': 'my-bucket', 'Key': 'my-key'}

        encoded = {
            'bucket': {'name': 'my-bucket'},
            'object': {'key': 'path/to/my+file.txt'}
        }
        assert s3_object_descriptor_from_event(encoded)['Key'] == 'path/to/my file.txt'
