package com.example.controller;

import mapper.UserMapper;  // 应触发 controller_import_mapper
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.RequestMapping;

@Controller
@RequestMapping("/user")
public class UserController {

    @Autowired
    private UserMapper userMapper;  // Controller 直接引用 Mapper

    @RequestMapping("/list")
    public String list() {
        userMapper.findAll();  // 跨层调用
        return "user/list";
    }
}
