"""
测试配置 — 共享 fixtures
"""

import os
import sys
import pytest
from pathlib import Path

# 确保 src 在 path 中
src_dir = Path(__file__).parent.parent / 'src'
sys.path.insert(0, str(src_dir))

# 重置配置缓存，避免测试间相互影响
from jcr.config import reset_config


@pytest.fixture(autouse=True)
def reset_config_before_test():
    """每个测试前重置配置缓存"""
    reset_config()


@pytest.fixture
def fixtures_dir():
    """测试 fixtures 目录"""
    return Path(__file__).parent / 'fixtures'


@pytest.fixture
def sample_java(fixtures_dir):
    """SampleBad.java 的路径"""
    return str(fixtures_dir / 'SampleBad.java')


@pytest.fixture
def user_controller(fixtures_dir):
    """UserController.java 的路径"""
    return str(fixtures_dir / 'UserController.java')


@pytest.fixture
def user_service(fixtures_dir):
    """UserService.java 的路径"""
    return str(fixtures_dir / 'UserService.java')


@pytest.fixture
def user_mapper_xml(fixtures_dir):
    """UserMapper.xml 的路径"""
    return str(fixtures_dir / 'UserMapper.xml')


@pytest.fixture
def sample_html(fixtures_dir):
    """sample.html 的路径"""
    return str(fixtures_dir / 'sample.html')
